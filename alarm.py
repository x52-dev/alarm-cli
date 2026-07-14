import argparse
import datetime
import logging
import time
import sys
import subprocess
import re
import os
import json
import signal
import select
from pathlib import Path
from typing import Optional, List

try:
    from zoneinfo import ZoneInfo, ZoneInfoNotFoundError
except ImportError:
    sys.exit("Critical: Python 3.9+ required for zoneinfo timezone support.")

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

# --- Process Management & Config Paths ---
ALARM_DIR = Path.home() / ".alarm"
PID_FILE = ALARM_DIR / "active_alarms.json"
CONFIG_FILE = ALARM_DIR / "config.json"

# --- Daemon Controller Functions ---
def load_json_file(filepath: Path) -> dict:
    if not filepath.exists(): return {}
    try:
        with open(filepath, 'r') as f: return json.load(f)
    except json.JSONDecodeError: return {}

def save_active_alarms(alarms: dict):
    ALARM_DIR.mkdir(exist_ok=True)
    with open(PID_FILE, 'w') as f: json.dump(alarms, f, indent=4)

def register_process(target_time_str: str, reminder_text: str, tz: str):
    alarms = load_json_file(PID_FILE)
    alarms[str(os.getpid())] = {
        "time": target_time_str,
        "timezone": tz or "Local",
        "reminder": reminder_text or "No text",
        "registered_at": datetime.datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    }
    save_active_alarms(alarms)

def unregister_process(pid=None):
    pid = str(pid or os.getpid())
    alarms = load_json_file(PID_FILE)
    if pid in alarms:
        del alarms[pid]
        save_active_alarms(alarms)

def handle_termination(signum, frame):
    logging.info(f"Process {os.getpid()} received termination signal. Cleaning up.")
    unregister_process()
    sys.exit(0)

signal.signal(signal.SIGINT, handle_termination)
signal.signal(signal.SIGTERM, handle_termination)

# --- Core Alarm Engine ---
class CLIAlarmClock:
    def __init__(self, target_time: str, voice: str, reminder: Optional[str], recu: Optional[List[str]], tz: Optional[str]):
        self.target_time_str = target_time
        self.voice = voice
        self.reminder = reminder
        self.tz = tz
        
        self.recu_num = int(recu[0]) if recu else 0
        self.recu_duration = int(recu[1]) if recu else 0
        self.recu_text = recu[2] if recu else ""
        
        if self.voice != "system":
            pygame.mixer.init()

    def _parse_target_time(self) -> datetime.datetime:
        """Parses time formats with Smart AM/PM Resolver and Timezone Awareness."""
        try:
            tz_info = ZoneInfo(self.tz) if self.tz else None
        except ZoneInfoNotFoundError:
            logging.error(f"Timezone '{self.tz}' not found. Use IANA formats like 'Asia/Tokyo'.")
            sys.exit(1)

        clean_time_str = self.target_time_str.strip().lower().replace(" ", "")
        has_meridian = 'am' in clean_time_str or 'pm' in clean_time_str
        
        if has_meridian:
            hour_match = re.search(r'^(\d{1,2})', clean_time_str)
            if hour_match and int(hour_match.group(1)) > 12:
                logging.error(f"Invalid input '{self.target_time_str}': You cannot use AM/PM with 24-hour time.")
                sys.exit(1)

        formats = ["%I:%M:%S%p", "%I:%M%p", "%H:%M:%S", "%H:%M", "%I%p", "%H%M", "%H"]
        now = datetime.datetime.now(tz=tz_info)
        target_dt = None
        
        for fmt in formats:
            try:
                parsed = datetime.datetime.strptime(clean_time_str, fmt)
                target_dt = now.replace(hour=parsed.hour, minute=parsed.minute, second=parsed.second, microsecond=0)
                break
            except ValueError:
                continue
                
        if not target_dt:
            logging.error(f"Invalid time format: '{self.target_time_str}'.")
            sys.exit(1)

        if not has_meridian and parsed.hour <= 12:
            next_occ = target_dt
            if next_occ <= now: next_occ += datetime.timedelta(days=1)
            if (next_occ - now).total_seconds() / 3600.0 > 12:
                target_dt += datetime.timedelta(hours=12) if target_dt.hour < 12 else datetime.timedelta(hours=-12)
                logging.info(f"Smart Resolver: Auto-adjusted to {target_dt.strftime('%H:%M')} {self.tz or 'Local'}.")

        return target_dt

    def _snooze_prompt(self) -> bool:
        """Interactive 10-second snooze window (Unix only). Handles detached background threads safely."""
        if not sys.stdin.isatty() or sys.platform == "win32":
            return False
            
        print("\n[SNOOZE] Press ENTER or 's' within 10 seconds to snooze for 5 minutes.")
        print("[QUIT]   Press 'q' or ignore to finish alarm.")
        
        try:
            r, _, _ = select.select([sys.stdin], [], [], 10)
            if r:
                line = sys.stdin.readline()
                if not line:  
                    return False
                    
                choice = line.strip().lower()
                if choice in ['', 's', 'snooze']: return True
                if choice == 'q': sys.exit(0)
        except Exception:
            return False
            
        return False

    def _play_system_fallback(self, current_text: Optional[str] = None):
        """Triggers the platform-specific native OS system sound and ensures TTS matches the current phase."""
        try:
            for _ in range(5):
                if sys.platform == "darwin":
                    # Fix: Now correctly uses the recurrence text if we are in the recurrence phase
                    speech = current_text if current_text else "Alarm! Time is up!"
                    subprocess.run(["say", speech], check=False)
                    subprocess.run(["afplay", "/System/Library/Sounds/Glass.aiff"], check=False)
                elif sys.platform == "win32":
                    import winsound
                    winsound.PlaySound("SystemHand", winsound.SND_ALIAS)
                    time.sleep(1)
                else:
                    subprocess.run(["paplay", "/usr/share/sounds/freedesktop/stereo/complete.oga"], capture_output=True)
        except Exception as e:
            logging.error(f"Fallback failed: {e}")

    def _play_audio(self, current_text: Optional[str] = None):
        if self.voice == "system":
            self._play_system_fallback(current_text)
            return

        file_path = Path(f"{self.voice}.mp3")
        if file_path.exists():
            try:
                pygame.mixer.music.load(str(file_path))
                pygame.mixer.music.play()
                while pygame.mixer.music.get_busy(): time.sleep(1)
            except Exception:
                self._play_system_fallback(current_text)
        else:
            self._play_system_fallback(current_text)

    def _show_popup(self, title: str, message: str):
        try:
            if sys.platform == "darwin":
                subprocess.run(["osascript", "-e", f'display notification "{message}" with title "{title}"'], check=True)
        except Exception as e:
            logging.warning(f"Popup failed: {e}")

    def _trigger_alarm(self, text_override: Optional[str] = None):
        display_text = text_override or self.reminder
        if display_text:
            logging.info(f"ALARM TRIGGERED: {display_text}")
            self._show_popup("Alarm Clock", display_text)
        else:
            logging.info("ALARM TRIGGERED!")
            
        # Pass the resolved text to audio so Mac TTS doesn't get stuck on the old reminder
        self._play_audio(display_text)

    def run(self):
        target_dt = self._parse_target_time()
        tz_info = ZoneInfo(self.tz) if self.tz else None
        now = datetime.datetime.now(tz=tz_info)

        if target_dt <= now:
            logging.warning(f"The time {target_dt.strftime('%H:%M')} has passed.")
            if not sys.stdin.isatty():
                sys.exit(1)
            try:
                choice = input("Set alarm for tomorrow instead? [Y/n]: ").strip().lower()
                if choice in ['', 'y', 'yes']:
                    target_dt += datetime.timedelta(days=1)
                else:
                    sys.exit(0)
            except (KeyboardInterrupt, EOFError):
                sys.exit(0)

        # Register to Process Manager
        register_process(target_dt.strftime('%H:%M:%S'), self.reminder, self.tz)
        
        wait_seconds = (target_dt - now).total_seconds()
        logging.info(f"Sleeping for {int(wait_seconds)} seconds...")
        
        try:
            time.sleep(wait_seconds)
            self._trigger_alarm()
            
            while self._snooze_prompt():
                logging.info("Snoozing for 5 minutes...")
                time.sleep(300)
                self._trigger_alarm()
            
            if self.recu_num > 0:
                for i in range(1, self.recu_num + 1):
                    logging.info(f"Recurrence {i}/{self.recu_num}: Waiting {self.recu_duration} seconds...")
                    time.sleep(self.recu_duration)
                    self._trigger_alarm(self.recu_text)
                    
            logging.info("Alarm lifecycle complete.")
            
        except KeyboardInterrupt:
            logging.info("Interrupted.")
        finally:
            unregister_process()

# --- Process Manager Commands ---
def do_list_alarms():
    alarms = load_json_file(PID_FILE)
    if not alarms:
        print("No active background alarms.")
        return
    print(f"{'PID':<8} | {'Target Time':<12} | {'Timezone':<15} | {'Reminder Text'}")
    print("-" * 65)
    for pid, data in list(alarms.items()):
        try:
            os.kill(int(pid), 0) # Check if process is alive
            print(f"{pid:<8} | {data['time']:<12} | {data['timezone']:<15} | {data['reminder']}")
        except OSError:
            unregister_process(pid)

def do_cancel_alarms(target: str):
    alarms = load_json_file(PID_FILE)
    if target == "all":
        for pid in list(alarms.keys()):
            try:
                os.kill(int(pid), signal.SIGTERM)
                print(f"Terminated alarm PID: {pid}")
            except OSError: pass
            unregister_process(pid)
    else:
        if target in alarms:
            try:
                os.kill(int(target), signal.SIGTERM)
                print(f"Terminated alarm PID: {target}")
            except OSError:
                print(f"Process {target} already dead.")
            unregister_process(target)
        else:
            print(f"No active alarm found with PID {target}.")

def main():
    user_config = load_json_file(CONFIG_FILE)
    
    parser = argparse.ArgumentParser(description="Enterprise CLI Alarm Clock")
    parser.add_argument("time", nargs="?", help="Mandatory target time (e.g., 14:30)")
    
    # Aliased flags for strict cross-compatibility
    parser.add_argument("-voice", "--voice", choices=["midi", "synth", "piano", "system"], default=user_config.get("default_voice", "system"))
    parser.add_argument("-r", "--reminder", dest="reminder", type=str)
    parser.add_argument("-tz", "--tz", dest="tz", type=str, default=user_config.get("default_tz", None), help="IANA Timezone (e.g., Asia/Tokyo)")
    parser.add_argument("-recu", "--recu", dest="recu", nargs=3, metavar=('NUM', 'DUR', 'TEXT'))
    
    parser.add_argument("--list", action="store_true", help="List active background alarms")
    parser.add_argument("--cancel", type=str, metavar="PID", help="Cancel background alarm by PID or 'all'")
    
    args = parser.parse_args()
    
    if args.list:
        do_list_alarms()
        sys.exit(0)
    if args.cancel:
        do_cancel_alarms(args.cancel)
        sys.exit(0)
        
    if not args.time:
        parser.error("The 'time' argument is mandatory unless using --list or --cancel.")
    
    clock = CLIAlarmClock(args.time, args.voice, args.reminder, args.recu, args.tz)
    clock.run()

if __name__ == "__main__":
    main()