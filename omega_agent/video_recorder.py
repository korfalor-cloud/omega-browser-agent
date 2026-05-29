"""
Video Recorder - FFmpeg-powered video recording, frame capture, and merging
"""

import asyncio
import logging
import os
import shutil
import struct
import tempfile
import time
from dataclasses import dataclass, field
from datetime import datetime
from enum import Enum
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

logger = logging.getLogger("omega_video_recorder")


class VideoCodec(Enum):
    H264 = "libx264"
    H265 = "libx265"
    VP8 = "libvpx"
    VP9 = "libvpx-vp9"
    AV1 = "libaom-av1"
    MPEG4 = "mpeg4"


class VideoFormat(Enum):
    MP4 = "mp4"
    WEBM = "webm"
    AVI = "avi"
    MKV = "mkv"
    MOV = "mov"


@dataclass
class VideoConfig:
    """Configuration for video recording"""
    fps: int = 10
    width: int = 1920
    height: int = 1080
    codec: VideoCodec = VideoCodec.H264
    output_format: VideoFormat = VideoFormat.MP4
    bitrate: str = "2M"
    quality: int = 23  # CRF value for x264/x265 (lower = better)
    pixel_format: str = "yuv420p"
    preset: str = "medium"  # ultrafast, fast, medium, slow, veryslow
    output_dir: str = ".omega_videos"


@dataclass
class RecordingSession:
    """Represents a single recording session"""
    session_id: str
    start_time: datetime
    end_time: Optional[datetime] = None
    frame_count: int = 0
    frames_dir: Optional[Path] = None
    output_file: Optional[Path] = None
    config: Optional[VideoConfig] = None
    is_active: bool = False


class FFmpegWrapper:
    """Low-level FFmpeg process management"""

    def __init__(self, ffmpeg_path: str = "ffmpeg"):
        self.ffmpeg_path = ffmpeg_path
        self._verified = False

    async def verify_installation(self) -> bool:
        """Check that FFmpeg is available"""
        if self._verified:
            return True
        try:
            proc = await asyncio.create_subprocess_exec(
                self.ffmpeg_path, "-version",
                stdout=asyncio.subprocess.PIPE,
                stderr=asyncio.subprocess.PIPE,
            )
            stdout, _ = await proc.communicate()
            if proc.returncode == 0:
                self._verified = True
                logger.info("FFmpeg verified: %s", stdout.decode().split("\n")[0])
                return True
        except FileNotFoundError:
            pass
        logger.error("FFmpeg not found at '%s'", self.ffmpeg_path)
        return False

    async def run(self, args: List[str], timeout: float = 300) -> Tuple[int, str, str]:
        """Run an FFmpeg command and return (returncode, stdout, stderr)"""
        cmd = [self.ffmpeg_path] + args
        logger.debug("FFmpeg command: %s", " ".join(cmd))
        proc = await asyncio.create_subprocess_exec(
            *cmd,
            stdout=asyncio.subprocess.PIPE,
            stderr=asyncio.subprocess.PIPE,
        )
        try:
            stdout, stderr = await asyncio.wait_for(proc.communicate(), timeout=timeout)
        except asyncio.TimeoutError:
            proc.kill()
            await proc.wait()
            raise TimeoutError(f"FFmpeg command timed out after {timeout}s")
        return proc.returncode, stdout.decode(), stderr.decode()

    async def encode_frames(
        self,
        frames_dir: Path,
        output_path: Path,
        config: VideoConfig,
    ) -> Path:
        """Encode a directory of frames into a video file"""
        await self.verify_installation()

        frame_pattern = str(frames_dir / "frame_%06d.png")
        cmd = [
            "-y",
            "-framerate", str(config.fps),
            "-i", frame_pattern,
            "-c:v", config.codec.value,
            "-pix_fmt", config.pixel_format,
            "-preset", config.preset,
        ]

        if config.codec in (VideoCodec.H264, VideoCodec.H265):
            cmd += ["-crf", str(config.quality)]
        else:
            cmd += ["-b:v", config.bitrate]

        cmd += [
            "-vf", f"scale={config.width}:{config.height}:force_original_aspect_ratio=decrease,pad={config.width}:{config.height}:(ow-iw)/2:(oh-ih)/2",
            str(output_path),
        ]

        returncode, stdout, stderr = await self.run(cmd)
        if returncode != 0:
            raise RuntimeError(f"FFmpeg encoding failed: {stderr}")
        logger.info("Encoded %s frames to %s", len(list(frames_dir.glob("frame_*.png"))), output_path)
        return output_path

    async def merge_videos(
        self,
        input_paths: List[Path],
        output_path: Path,
        config: VideoConfig,
    ) -> Path:
        """Merge multiple video files into one"""
        await self.verify_installation()

        if not input_paths:
            raise ValueError("No input videos to merge")

        # Create a concat list file
        with tempfile.NamedTemporaryFile(mode="w", suffix=".txt", delete=False) as f:
            concat_file = f.name
            for path in input_paths:
                f.write(f"file '{path.resolve()}'\n")

        try:
            cmd = [
                "-y",
                "-f", "concat",
                "-safe", "0",
                "-i", concat_file,
                "-c:v", config.codec.value,
                "-pix_fmt", config.pixel_format,
            ]

            if config.codec in (VideoCodec.H264, VideoCodec.H265):
                cmd += ["-crf", str(config.quality)]
            else:
                cmd += ["-b:v", config.bitrate]

            cmd += ["-movflags", "+faststart", str(output_path)]

            returncode, stdout, stderr = await self.run(cmd)
            if returncode != 0:
                raise RuntimeError(f"FFmpeg merge failed: {stderr}")
        finally:
            os.unlink(concat_file)

        logger.info("Merged %d videos into %s", len(input_paths), output_path)
        return output_path

    async def extract_frames(
        self,
        video_path: Path,
        output_dir: Path,
        interval: float = 1.0,
    ) -> List[Path]:
        """Extract frames from a video at a given interval (seconds)"""
        await self.verify_installation()
        output_dir.mkdir(parents=True, exist_ok=True)

        frame_pattern = str(output_dir / "frame_%06d.png")
        cmd = [
            "-y",
            "-i", str(video_path),
            "-vf", f"fps=1/{interval}",
            frame_pattern,
        ]

        returncode, stdout, stderr = await self.run(cmd)
        if returncode != 0:
            raise RuntimeError(f"Frame extraction failed: {stderr}")

        frames = sorted(output_dir.glob("frame_*.png"))
        logger.info("Extracted %d frames from %s", len(frames), video_path)
        return frames

    async def get_video_info(self, video_path: Path) -> Dict[str, Any]:
        """Probe video file and return metadata"""
        await self.verify_installation()

        ffprobe = self.ffmpeg_path.replace("ffmpeg", "ffprobe")
        cmd = [
            ffprobe,
            "-v", "quiet",
            "-print_format", "json",
            "-show_format",
            "-show_streams",
            str(video_path),
        ]
        proc = await asyncio.create_subprocess_exec(
            *cmd,
            stdout=asyncio.subprocess.PIPE,
            stderr=asyncio.subprocess.PIPE,
        )
        stdout, stderr = await proc.communicate()
        if proc.returncode != 0:
            raise RuntimeError(f"ffprobe failed: {stderr.decode()}")

        import json
        return json.loads(stdout.decode())


class FrameBuffer:
    """Manages a ring buffer of raw frame bytes for efficient memory use"""

    def __init__(self, max_frames: int = 10000, persist_dir: Optional[Path] = None):
        self.max_frames = max_frames
        self.persist_dir = persist_dir
        self._frames: List[bytes] = []
        self._frame_paths: List[Path] = []
        self._overflow_to_disk = False
        self._frame_index = 0

        if persist_dir:
            persist_dir.mkdir(parents=True, exist_ok=True)
            self._overflow_to_disk = True

    def add_frame(self, frame_data: bytes) -> int:
        """Add a frame to the buffer, returns frame index"""
        idx = self._frame_index
        self._frame_index += 1

        if self._overflow_to_disk and len(self._frames) >= self.max_frames:
            self._flush_to_disk()

        self._frames.append(frame_data)
        return idx

    def _flush_to_disk(self):
        """Flush in-memory frames to disk"""
        if not self.persist_dir:
            return
        for i, frame in enumerate(self._frames):
            frame_path = self.persist_dir / f"frame_{self._frame_index - len(self._frames) + i:06d}.png"
            with open(frame_path, "wb") as f:
                f.write(frame)
            self._frame_paths.append(frame_path)
        self._frames.clear()

    def get_all_frames(self) -> List[bytes]:
        """Get all frames (from memory and disk)"""
        frames = []
        for path in self._frame_paths:
            with open(path, "rb") as f:
                frames.append(f.read())
        frames.extend(self._frames)
        return frames

    def save_frames_to_dir(self, output_dir: Path) -> int:
        """Save all buffered frames to a directory as numbered PNGs"""
        output_dir.mkdir(parents=True, exist_ok=True)
        count = 0

        # Disk-resident frames
        for path in self._frame_paths:
            dest = output_dir / f"frame_{count:06d}.png"
            shutil.copy2(path, dest)
            count += 1

        # Memory-resident frames
        for frame in self._frames:
            frame_path = output_dir / f"frame_{count:06d}.png"
            with open(frame_path, "wb") as f:
                f.write(frame)
            count += 1

        return count

    def clear(self):
        """Clear all buffered frames"""
        self._frames.clear()
        self._frame_paths.clear()
        self._frame_index = 0
        if self.persist_dir and self.persist_dir.exists():
            shutil.rmtree(self.persist_dir, ignore_errors=True)
            self.persist_dir.mkdir(parents=True, exist_ok=True)

    @property
    def frame_count(self) -> int:
        return len(self._frame_paths) + len(self._frames)

    @property
    def memory_usage_mb(self) -> float:
        return sum(len(f) for f in self._frames) / (1024 * 1024)


class VideoRecorder:
    """
    Complete video recording system with FFmpeg integration.
    Captures frames from a Playwright page, encodes to video, and supports merging.
    """

    def __init__(
        self,
        config: Optional[VideoConfig] = None,
        ffmpeg_path: str = "ffmpeg",
    ):
        self.config = config or VideoConfig()
        self.ffmpeg = FFmpegWrapper(ffmpeg_path)
        self._sessions: Dict[str, RecordingSession] = {}
        self._active_buffers: Dict[str, FrameBuffer] = {}
        self._capture_tasks: Dict[str, asyncio.Task] = {}

    async def start_recording(
        self,
        page,
        session_id: Optional[str] = None,
        config: Optional[VideoConfig] = None,
    ) -> str:
        """
        Start recording a browser page.

        Args:
            page: Playwright Page object to capture
            session_id: Optional identifier for the recording session
            config: Optional per-session config override

        Returns:
            The session ID
        """
        cfg = config or self.config
        session_id = session_id or f"rec_{datetime.now().strftime('%Y%m%d_%H%M%S')}"

        frames_dir = Path(cfg.output_dir) / f"frames_{session_id}"
        frames_dir.mkdir(parents=True, exist_ok=True)

        session = RecordingSession(
            session_id=session_id,
            start_time=datetime.now(),
            frames_dir=frames_dir,
            config=cfg,
            is_active=True,
        )
        self._sessions[session_id] = session

        buffer = FrameBuffer(persist_dir=frames_dir / "buffer")
        self._active_buffers[session_id] = buffer

        # Launch capture loop as background task
        task = asyncio.create_task(self._capture_loop(page, session_id, cfg))
        self._capture_tasks[session_id] = task

        logger.info("Started recording session '%s' (fps=%d, %dx%d)", session_id, cfg.fps, cfg.width, cfg.height)
        return session_id

    async def _capture_loop(self, page, session_id: str, config: VideoConfig):
        """Continuously capture frames from the page"""
        buffer = self._active_buffers[session_id]
        session = self._sessions[session_id]
        interval = 1.0 / config.fps

        while session.is_active:
            try:
                screenshot = await page.screenshot(type="png")
                buffer.add_frame(screenshot)
                session.frame_count += 1
            except Exception as e:
                logger.warning("Frame capture error in session '%s': %s", session_id, e)
            await asyncio.sleep(interval)

    async def stop_recording(self, session_id: str, encode: bool = True) -> Optional[Path]:
        """
        Stop a recording session and optionally encode the video.

        Args:
            session_id: The session to stop
            encode: Whether to encode frames into a video file

        Returns:
            Path to the encoded video file, or None if encode=False
        """
        if session_id not in self._sessions:
            raise ValueError(f"No active session '{session_id}'")

        session = self._sessions[session_id]
        session.is_active = False
        session.end_time = datetime.now()

        # Wait for capture task to finish
        if session_id in self._capture_tasks:
            task = self._capture_tasks.pop(session_id)
            try:
                await asyncio.wait_for(task, timeout=5.0)
            except (asyncio.TimeoutError, asyncio.CancelledError):
                pass

        buffer = self._active_buffers.get(session_id)
        config = session.config or self.config

        logger.info(
            "Stopped session '%s': %d frames captured in %.1f seconds",
            session_id,
            session.frame_count,
            (session.end_time - session.start_time).total_seconds(),
        )

        if not encode or not buffer or buffer.frame_count == 0:
            return None

        # Save frames to disk for encoding
        encode_dir = Path(config.output_dir) / f"encode_{session_id}"
        buffer.save_frames_to_dir(encode_dir)

        # Encode
        ext = config.output_format.value
        output_path = Path(config.output_dir) / f"{session_id}.{ext}"
        try:
            result = await self.ffmpeg.encode_frames(encode_dir, output_path, config)
            session.output_file = result
            return result
        except Exception as e:
            logger.error("Encoding failed for session '%s': %s", session_id, e)
            raise
        finally:
            # Cleanup temp encode dir
            shutil.rmtree(encode_dir, ignore_errors=True)
            if session_id in self._active_buffers:
                self._active_buffers[session_id].clear()
                del self._active_buffers[session_id]

    async def capture_screenshot(
        self,
        page,
        output_path: Optional[Path] = None,
        full_page: bool = False,
    ) -> bytes:
        """Capture a single screenshot from the page"""
        screenshot = await page.screenshot(type="png", full_page=full_page)
        if output_path:
            output_path = Path(output_path)
            output_path.parent.mkdir(parents=True, exist_ok=True)
            with open(output_path, "wb") as f:
                f.write(screenshot)
            logger.info("Screenshot saved to %s", output_path)
        return screenshot

    async def capture_element_screenshot(
        self,
        page,
        selector: str,
        output_path: Optional[Path] = None,
    ) -> bytes:
        """Capture a screenshot of a specific element"""
        element = await page.query_selector(selector)
        if not element:
            raise ValueError(f"Element not found: {selector}")
        screenshot = await element.screenshot(type="png")
        if output_path:
            output_path = Path(output_path)
            output_path.parent.mkdir(parents=True, exist_ok=True)
            with open(output_path, "wb") as f:
                f.write(screenshot)
        return screenshot

    async def merge_recordings(
        self,
        session_ids: List[str],
        output_filename: Optional[str] = None,
    ) -> Path:
        """
        Merge multiple recording sessions into a single video.

        Args:
            session_ids: List of session IDs to merge (in order)
            output_filename: Output filename (auto-generated if None)

        Returns:
            Path to the merged video
        """
        input_paths = []
        config = self.config

        for sid in session_ids:
            session = self._sessions.get(sid)
            if not session:
                raise ValueError(f"Session '{sid}' not found")
            if session.output_file and session.output_file.exists():
                input_paths.append(session.output_file)
                config = session.config or config
            else:
                logger.warning("Session '%s' has no output file, skipping", sid)

        if not input_paths:
            raise ValueError("No valid sessions to merge")

        if not output_filename:
            timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
            ext = config.output_format.value
            output_filename = f"merged_{timestamp}.{ext}"

        output_path = Path(config.output_dir) / output_filename
        return await self.ffmpeg.merge_videos(input_paths, output_path, config)

    async def merge_video_files(
        self,
        video_paths: List[Path],
        output_path: Path,
        config: Optional[VideoConfig] = None,
    ) -> Path:
        """Merge arbitrary video files on disk"""
        cfg = config or self.config
        return await self.ffmpeg.merge_videos(video_paths, output_path, cfg)

    async def extract_frames_from_video(
        self,
        video_path: Path,
        output_dir: Optional[Path] = None,
        interval: float = 1.0,
    ) -> List[Path]:
        """Extract frames from an existing video file"""
        if output_dir is None:
            output_dir = Path(self.config.output_dir) / f"extracted_{int(time.time())}"
        return await self.ffmpeg.extract_frames(video_path, output_dir, interval)

    async def get_video_info(self, video_path: Path) -> Dict[str, Any]:
        """Get metadata about a video file"""
        return await self.ffmpeg.get_video_info(video_path)

    def get_session(self, session_id: str) -> Optional[RecordingSession]:
        """Get info about a recording session"""
        return self._sessions.get(session_id)

    def list_sessions(self) -> List[Dict[str, Any]]:
        """List all recording sessions"""
        result = []
        for sid, session in self._sessions.items():
            result.append({
                "session_id": sid,
                "start_time": session.start_time.isoformat(),
                "end_time": session.end_time.isoformat() if session.end_time else None,
                "frame_count": session.frame_count,
                "is_active": session.is_active,
                "output_file": str(session.output_file) if session.output_file else None,
            })
        return result

    async def create_timelapse(
        self,
        page,
        duration_seconds: int,
        capture_interval: float = 1.0,
        output_fps: int = 30,
        output_filename: Optional[str] = None,
    ) -> Path:
        """
        Create a timelapse video by capturing at intervals and encoding at higher fps.

        Args:
            page: Playwright page to capture
            duration_seconds: Total duration to capture
            capture_interval: Seconds between captures
            output_fps: FPS of the output video (faster = more timelapse effect)
            output_filename: Output filename

        Returns:
            Path to the timelapse video
        """
        cfg = VideoConfig(
            fps=output_fps,
            width=self.config.width,
            height=self.config.height,
            codec=self.config.codec,
            output_format=self.config.output_format,
            output_dir=self.config.output_dir,
        )

        session_id = f"timelapse_{datetime.now().strftime('%Y%m%d_%H%M%S')}"
        frames_dir = Path(cfg.output_dir) / f"frames_{session_id}"
        frames_dir.mkdir(parents=True, exist_ok=True)

        frame_count = 0
        start = time.monotonic()
        while time.monotonic() - start < duration_seconds:
            try:
                screenshot = await page.screenshot(type="png")
                frame_path = frames_dir / f"frame_{frame_count:06d}.png"
                with open(frame_path, "wb") as f:
                    f.write(screenshot)
                frame_count += 1
            except Exception as e:
                logger.warning("Timelapse capture error: %s", e)
            await asyncio.sleep(capture_interval)

        if frame_count == 0:
            raise RuntimeError("No frames captured for timelapse")

        if not output_filename:
            output_filename = f"timelapse_{session_id}.{cfg.output_format.value}"

        output_path = Path(cfg.output_dir) / output_filename
        result = await self.ffmpeg.encode_frames(frames_dir, output_path, cfg)
        shutil.rmtree(frames_dir, ignore_errors=True)
        logger.info("Created timelapse '%s' with %d frames", output_filename, frame_count)
        return result
