# Enterprise CLI Alarm Clock
A highly resilient, zero-DB Command Line Alarm Clock built in Python. Designed for strict background execution, dynamic process management, interactive terminal workflows, and timezone-aware arithmetic.

## 🚀 Architectural Features

* **The Daemon Controller:** Employs a custom file-based tracking registry (`~/.cli_alarm/active_alarms.json`) mapped to OS-level PIDs to track, list, and safely terminate background threads without requiring a database.
* **Smart AM/PM Resolver:** Automatically calculates time deltas. If inputting `3` at 10:00 AM, the engine mathematically determines 3:00 AM is illogical (>12 hours away) and resolves to 3:00 PM today.
* **Interactive TTY Snooze:** Utilizes Unix non-blocking I/O (`select`) to inject a 10-second interactive snooze window immediately following an alarm trigger, overriding standard execution flow if intercepted. 
* **Global Timezone Support:** Native `zoneinfo` integration securely calculates sleep durations across IANA time zones (e.g., setting an alarm for `14:30 -tz Asia/Tokyo` from a local machine).
* **Custom Configuration Injection:** Supports `~/.cli_alarm/config.json`. If present, the app injects these values dynamically to override `argparse` defaults.
* **Aggressive Failsafes:** Implements DRY fallback logic. If `piano.mp3` is missing or corrupted, the system catches the exception and routes to macOS native `say` and `afplay` commands to read text aloud instead of failing silently.

---

## ⚙️ Configuration Setup (Optional)
To avoid typing the same flags, create a configuration file at `~/.cli_alarm/config.json`:
```json
{
    "default_voice": "piano",
    "default_tz": "Asia/Kolkata"
}

---

## ⚙️ Parameters & Usage

The application is executed via the `alarm.sh` wrapper script, which automatically provisions an isolated Python virtual environment, installs required dependencies silently, and safely passes all arguments down to the Python decision engine.

### Mandatory Parameter

| Argument | Description | Examples |
| --- | --- | --- |
| `time` | The target time for your alarm. The parser strips accidental spaces and handles multiple formats natively. | `14:30`, `1430` (military), `14` (hour only), `2pm`, `2:30pm`, `2 : 30 PM` |

### Optional Parameters

| Flag | Description | Default |
| --- | --- | --- |
| `-voice` | Selects the audio profile. Options: `piano`, `synth`, `midi`, `system`. Requires a corresponding `.mp3` file in the root directory. If set to `system` (or if the MP3 is missing), triggers the aggressive OS-level fallback loop. | `system` |
| `-r`, `--reminder` | String text to display in the OS-level GUI popup (and read aloud via Text-to-Speech on Mac). If omitted, the alarm executes purely in the terminal window. | `None` |
| `-recu` | Initiates a recurrence loop *after* the initial alarm. Requires exactly 3 arguments: <br>

<br>1. `NUM`: Times to repeat.<br>

<br>2. `DURATION`: Interval in **seconds** (e.g., 300 = 5 mins).<br>

<br>3. `TEXT`: Popup/speech text for the recurrences. | `None` |

---

## 🛠️ Execution Examples

### 1. The Quick Command (Smart Resolving)

```bash
./alarm.sh 3

```

*If it is currently 10:00 AM, the system calculates that 3:00 AM is >12 hours away, and automatically schedules the alarm for 3:00 PM today using the basic system sound.*

### 2. The Fully Loaded Workflow

```bash
./alarm.sh 11:15am -voice piano -r "Deploy to production" -recu 3 300 "Check deployment status"

```

*Plays `piano.mp3` and shows a "Deploy to production" popup at 11:15 AM. Repeats 3 times, every 5 minutes (300s), saying "Check deployment status."*

### 3. Background Daemon Execution (`nohup`)

To run the alarm continuously without keeping your terminal emulator open, push the process to a detached background thread.

```bash
nohup ./alarm.sh 14:30 -voice synth -r "Stand Up" > alarm.log 2>&1 &

```

**How this works:**

* `nohup`: Instructs the OS to ignore the `HUP` (hangup) signal sent when a terminal window closes.
* `> alarm.log 2>&1`: Redirects all standard output and error logs to a text file so you can check the alarm's status later (`tail -f alarm.log`).
* `&`: Instantly returns your shell prompt, putting the alarm task in the background.

**Managing Background Alarms:**
If you need to cancel an alarm running in the background, find its Process ID (PID) and terminate it:

```bash
ps aux | grep alarm.py
kill <PID>

```


