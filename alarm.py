import argparse
import datetime
import logging
import time
import sys
import subprocess
import re
from pathlib import Path
from typing import Optional, List

try:
    import pygame
except ImportError as e:
    sys.exit(f"Critical Dependency Missing: {e}. Ensure you run via alarm.sh")

# Configure enterprise-grade logging
logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s | %(levelname)-8s | %(message)s",
    datefmt="%Y-%m-%d %H:%M:%S"
)

class CLIAlarmClock:
    """Enterprise CLI Alarm Clock handling parsing, scheduling, and notifications."""
    
    def __init__(self, target_time: str, voice: str, reminder: Optional[str], recu: Optional[List[str]]):
        self.target_time_str = target_time
        self.voice = voice
        self.reminder = reminder
        
        # Parse recurrence logic gracefully
        self.recu_num = int(recu[0]) if recu else 0
        self.recu_duration = int(recu[1]) if recu else 0
        self.recu_text = recu[2] if recu else ""
        
        if self.voice != "system":
            pygame.mixer.init()

    def _parse_target_time(self) -> datetime.datetime:
        """Parses various 12-hour/24-hour formats with a Smart AM/PM Resolver."""
        clean_time_str = self.target_time_str.strip().lower().replace(" ", "")
        has_meridian = 'am' in clean_time_str or 'pm' in clean_time_str
        
        # 1. Strict Validation: Catch illogical inputs like '15:04am'
        if has_meridian:
            hour_match = re.search(r'^(\d{1,2})', clean_time_str)
            if hour_match and int(hour_match.group(1)) > 12:
                logging.error(f"Invalid input '{self.target_time_str}': You cannot use AM/PM with 24-hour time (>12).")
                sys.exit(1)

        formats = [
            "%I:%M:%S%p", "%I:%M%p", "%H:%M:%S", "%H:%M", "%I%p", "%H%M", "%H"
        ]
        
        now = datetime.datetime.now()
        target_dt = None
        
        for fmt in formats:
            try:
                parsed = datetime.datetime.strptime(clean_time_str, fmt)
                target_dt = now.replace(hour=parsed.hour, minute=parsed.minute, second=parsed.second, microsecond=0)
                break
            except ValueError:
                continue
                
        if not target_dt:
            logging.error(f"Invalid time format: '{self.target_time_str}'. Try formats like 14:30, 2pm, or 2:30pm.")
            sys.exit(1)

        # 2. Smart AM/PM Resolver (If AM/PM is omitted and hour <= 12)
        if not has_meridian and parsed.hour <= 12:
            # Calculate when this literal time next occurs
            next_occurrence = target_dt
            if next_occurrence <= now:
                next_occurrence += datetime.timedelta(days=1)
                
            # If the literal occurrence is > 12 hours away, flip to the other half of the day
            diff_hours = (next_occurrence - now).total_seconds() / 3600.0
            
            if diff_hours > 12:
                if target_dt.hour < 12:
                    target_dt += datetime.timedelta(hours=12)
                elif target_dt.hour == 12:
                    target_dt -= datetime.timedelta(hours=12)
                    
                logging.info(f"Smart Time Resolver: Auto-adjusted to {target_dt.strftime('%H:%M')} because the other option was >12 hours away.")

        return target_dt

    def _play_system_fallback(self):
        """Triggers the platform-specific native OS system sound repeatedly so it is not ignored."""
        try:
            for _ in range(5):
                if sys.platform == "darwin":  # macOS
                    speech_text = self.reminder if self.reminder else "Alarm! Time is up!"
                    subprocess.run(["say", speech_text], check=False)
                    subprocess.run(["afplay", "/System/Library/Sounds/Glass.aiff"], check=False)
                elif sys.platform == "win32":  # Windows
                    import winsound
                    winsound.PlaySound("SystemHand", winsound.SND_ALIAS)
                    time.sleep(1)
                else:  # Linux / Unix
                    result = subprocess.run(["paplay", "/usr/share/sounds/freedesktop/stereo/complete.oga"], capture_output=True)
                    if result.returncode != 0:
                        print('\a\a\a', end='\r') 
                        sys.stdout.flush()
                        time.sleep(1)
        except Exception as e:
            logging.error(f"Native audio fallback also failed: {e}")

    def _play_audio(self):
        """Attempts to play the requested MP3 profile, or defaults straight to system sound."""
        if self.voice == "system":
            self._play_system_fallback()
            return

        file_path = Path(f"{self.voice}.mp3")
        
        if file_path.exists():
            try:
                pygame.mixer.music.load(str(file_path))
                pygame.mixer.music.play()
                while pygame.mixer.music.get_busy():
                    time.sleep(1)
            except Exception as e:
                logging.error(f"Audio playback failed ({e}). Executing system fallback.")
                self._play_system_fallback()
        else:
            logging.warning(f"Audio file '{self.voice}.mp3' not found. Executing system fallback.")
            self._play_system_fallback()

    def _show_popup(self, title: str, message: str):
        """Triggers an OS-level notification using native APIs."""
        try:
            if sys.platform == "darwin":
                apple_script = f'display notification "{message}" with title "{title}"'
                subprocess.run(["osascript", "-e", apple_script], check=True)
            else:
                from plyer import notification
                notification.notify(
                    title=title,
                    message=message,
                    app_name="CLI Alarm Clock",
                    timeout=10
                )
        except Exception as e:
            logging.warning(f"Failed to trigger GUI popup: {e}")

    def _trigger_alarm(self, text_override: Optional[str] = None):
        """Executes the alarm payload (audio + optional notification)."""
        display_text = text_override or self.reminder
        
        if display_text:
            logging.info(f"ALARM TRIGGERED: {display_text}")
            self._show_popup("Alarm Clock", display_text)
        else:
            logging.info("ALARM TRIGGERED!")
            
        self._play_audio()

    def run(self):
        """Main evaluation and execution loop."""
        target_dt = self._parse_target_time()
        now = datetime.datetime.now()

        # --- Interactive Next-Day Logic ---
        if target_dt <= now:
            logging.warning(f"The time {target_dt.strftime('%H:%M')} has already passed for today.")
            
            # Failsafe if running in the background via nohup
            if not sys.stdin.isatty():
                logging.error("Terminal detached. Cannot prompt for next-day confirmation. Exiting.")
                sys.exit(1)
                
            try:
                choice = input("Do you want to set this alarm for tomorrow instead? [Y/n]: ").strip().lower()
                if choice in ['', 'y', 'yes']:
                    target_dt += datetime.timedelta(days=1)
                    logging.info(f"Alarm rescheduled for tomorrow at {target_dt.strftime('%Y-%m-%d %H:%M:%S')}")
                else:
                    logging.info("Alarm cancelled by user.")
                    sys.exit(0)
            except (KeyboardInterrupt, EOFError):
                print("\n")
                logging.info("Operation cancelled. Exiting.")
                sys.exit(0)

        wait_seconds = (target_dt - now).total_seconds()
        logging.info(f"Alarm set for {target_dt.strftime('%H:%M:%S')}. Sleeping for {int(wait_seconds)} seconds...")
        
        try:
            time.sleep(wait_seconds)
            self._trigger_alarm()
            
            if self.recu_num > 0:
                logging.info(f"Initiating recurrence: {self.recu_num} times, every {self.recu_duration}s.")
                for i in range(1, self.recu_num + 1):
                    logging.info(f"Waiting {self.recu_duration}s for recurrence {i}/{self.recu_num}...")
                    time.sleep(self.recu_duration)
                    self._trigger_alarm(self.recu_text)
                    
            logging.info("Alarm lifecycle complete. Shutting down gracefully.")
            
        except KeyboardInterrupt:
            print("\n")
            logging.info("Process interrupted by user. Exiting.")
            sys.exit(0)

def main():
    parser = argparse.ArgumentParser(
        description="Enterprise CLI Alarm Clock",
        formatter_class=argparse.RawTextHelpFormatter
    )
    
    parser.add_argument("time", help="Mandatory target time (e.g., 14:30, 1430, 2pm, 2)")
    parser.add_argument("-voice", choices=["midi", "synth", "piano", "system"], default="system", 
                        help="Audio profile selection. Defaults to basic system sound.")
    parser.add_argument("-r", "--reminder", dest="reminder", type=str, 
                        help="Popup reminder text. If omitted, no popup is triggered.")
    parser.add_argument("-recu", nargs=3, metavar=('NUM', 'DURATION', 'TEXT'), 
                        help="Recurrence parameters: <number_of_times> <interval_in_seconds> <popup_text>")
    
    args = parser.parse_args()
    
    clock = CLIAlarmClock(
        target_time=args.time,
        voice=args.voice,
        reminder=args.reminder,
        recu=args.recu
    )
    clock.run()

if __name__ == "__main__":
    main()