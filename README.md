# Rocket City Curling Club Draw Timer

A curling draw timer for leagues, bonspiels and other events. Run it on a computer or Raspberry Pi and use a web browser to control the countdown, display it on a rink-facing monitor, or include it in an OBS livestream.

## Features

- Mobile-friendly controls with selectable draw presets and custom timing.
- Fullscreen countdown with color-coded warnings, end and stone pacing indicators, and configurable final-end messages.
- Optional automatic return to the ready screen after the maximum draw time.
- Read-only, transparent OBS overlay synchronized with the physical timer.
- Shared timer state saved locally in SQLite, so refreshing a browser does not reset the draw.
- Three access modes: same-computer control, password-protected network control, and control over a dedicated password-protected Wi-Fi hotspot.
- No internet connection or cloud service required for local operation.

## Quick start

### Requirements

- Python 3.11 or newer.
- A modern web browser.
- A computer capable of running the application and displaying the timer. A Raspberry Pi with Raspberry Pi OS Desktop and Chromium is suitable for a dedicated display.

These setup commands use Bash on Linux, Raspberry Pi OS or macOS. Internet access is normally needed to download the software and install dependencies, but not to run the timer locally afterward.

### 1. Install

Download or clone this repository, then open a terminal in its root directory (the directory containing `app.py`).

```bash
git clone https://github.com/Rocket-City-Curling-Club/timer.git
cd timer

python3 -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements.txt
```

If you already downloaded the repository, skip the first two commands and start from its root directory.

### 2. Set up local-only control

Create a file named `.env.local` in the repository root with these contents:

```ini
RCCC_TIMER_REQUIRE_PASSCODE=false
RCCC_TIMER_CONTROL_CIDR=127.0.0.1/32
RCCC_TIMER_CONTROL_URL=http://127.0.0.1:5006/control
```

This mode allows operation without a passcode from the computer running the application.

### 3. Start the server

From the repository root, run the included local launch script:

```bash
bash run-local.sh
```

The script uses `.env.local`, clears previously exported control settings, and starts the server on localhost. Alternatively, with the virtual environment activated, run these commands manually:

```bash
unset RCCC_TIMER_REQUIRE_PASSCODE RCCC_TIMER_CONTROL_CIDR RCCC_TIMER_CONTROL_PASSCODE RCCC_TIMER_CONTROL_URL
set -a
source .env.local
set +a

python -m uvicorn app:create_app --factory --host 127.0.0.1 --port 5006 --workers 1 --no-proxy-headers
```

The `set -a` and `set +a` commands make the values in your `.env.local` file available to the application. The file is not automatically loaded by Uvicorn.

Open the following pages in your browser:

| Page | URL |
|---|---|
| Control | http://127.0.0.1:5006/control |
| Rink display | http://127.0.0.1:5006/display |
| OBS overlay | http://127.0.0.1:5006/overlay |

Use separate browser windows if you want to control the timer while displaying it on a second monitor. Press F11 (or use your browser's fullscreen command) to maximize the display.

Keep the server running while the timer is in use. Press Ctrl+C in the terminal to stop it.

## Operating the timer

1. Open the control page. Enter the volunteer access code if prompted.
2. Select a draw preset, or choose Custom timer.
3. Review the countdown, maximum time, warning threshold and pacing settings. Expand **Adjust preset settings** to make changes for the current draw only.
4. If the draw is starting late, enter the number of minutes already elapsed.
5. Press **Start draw** and confirm.
6. During a draw, use the controls to pause, resume or adjust the timer by one minute as necessary.
7. End the draw manually or allow it to reach the configured maximum time.

When a draw is running, all connected displays and OBS overlays follow the same timer. Closing the control page does not stop the draw, and refreshing a display does not restart it.

## Access modes

Choose one of the following configurations based on how volunteers will operate the timer. Use `.env.local` for the local-only launch script and `.env` for either network mode. Each example provides the complete contents of the corresponding environment file. Replace example network addresses with the actual addresses of the computer running the timer.

| Mode | Control access | Additional passcode | Remote displays / OBS |
|---|---|---|---|
| Local only | Same computer | No | No, with the default local binding |
| Passcode | Approved local network devices | Yes | Yes |
| Hotspot | Dedicated, protected Wi-Fi network | No | Yes, through approved network connections |

### Local only

Use this configuration when the timer and controls are on the same computer.

```ini
RCCC_TIMER_REQUIRE_PASSCODE=false
RCCC_TIMER_CONTROL_CIDR=127.0.0.1/32
RCCC_TIMER_CONTROL_URL=http://127.0.0.1:5006/control
```

Save these settings in `.env.local` and run `bash run-local.sh`, or start Uvicorn manually as shown in Quick start. The control page does not require a passcode, and the ready screen hides the QR code.

### Passcode-protected network control

Use this configuration when volunteers control the timer from phones or computers on a trusted network.

```ini
RCCC_TIMER_REQUIRE_PASSCODE=true
RCCC_TIMER_CONTROL_URL=http://192.168.1.50:5006/control
```

If no access code is specified, the application generates one on first launch. To retrieve it after starting the application, open another terminal in the repository root and run:

```bash
cat data/control-key.txt
```

To choose your own passcode instead, add a unique value of at least 12 characters to the environment file:

```ini
RCCC_TIMER_CONTROL_PASSCODE=REPLACE_WITH_YOUR_OWN_SECRET
```

Replace the placeholder with a real secret; do not use or publish the example value.

Start Uvicorn with `--host 0.0.0.0` so devices on the approved network can connect. Restrict TCP port 5006 to those networks using the host firewall. The application passcode is intended for trusted local use, not public internet exposure.

### Passwordless hotspot control

Use this configuration when the timer host has a dedicated WPA2/WPA3-protected Wi-Fi hotspot for authorized volunteers. The hotspot and its firewall must be configured separately; the timer application does not create or manage wireless networks.

```ini
RCCC_TIMER_REQUIRE_PASSCODE=false
RCCC_TIMER_CONTROL_CIDR=10.42.0.1/24
RCCC_TIMER_CONTROL_URL=http://10.42.0.1:5006/control
```

The example assumes the host's hotspot address is `10.42.0.1` and the subnet is `10.42.0.0/24`. Use the host's actual interface address and prefix, not just the network address.

Start Uvicorn with `--host 0.0.0.0` so phones and authorized overlay clients can connect.

Volunteers join the protected hotspot, scan the control QR code on the ready screen, select a preset and start the draw. The QR code opens the control page; it does not connect the phone to Wi-Fi. No separate application passcode is needed. The backend only allows control requests from the configured control subnet that are directed to its configured interface address.

**Required security setup:** Use a strong hotspot password, restrict traffic to the hotspot address arriving from other interfaces, and block bridging, IP forwarding and internet sharing between the hotspot and other networks. Restrict SSH and other administration services to authorized technical personnel. Verify that control requests from other networks are denied. Never expose hotspot-only authorization to the internet.

### Starting the network modes

After creating or updating the `.env` file, stop any running timer server before restarting it. From the repository root:

```bash
source .venv/bin/activate

unset RCCC_TIMER_REQUIRE_PASSCODE RCCC_TIMER_CONTROL_CIDR RCCC_TIMER_CONTROL_PASSCODE RCCC_TIMER_CONTROL_URL
set -a
source .env
set +a

python -m uvicorn app:create_app --factory --host 0.0.0.0 --port 5006 --workers 1 --no-proxy-headers
```

The `unset` command prevents old settings from a previously selected mode from being reused accidentally. Keep `--no-proxy-headers` enabled when authorization depends on the client's actual network connection.

On a phone connected to the appropriate network, open the address configured in `RCCC_TIMER_CONTROL_URL`. This must be reachable from the phone; `127.0.0.1` and `localhost` refer to the phone itself.

### Environment variable reference

| Variable | Default | Description |
|---|---|---|
| `RCCC_TIMER_REQUIRE_PASSCODE` | `true` | Require an application access code; accepts `true` or `false`. |
| `RCCC_TIMER_CONTROL_PASSCODE` | Generated automatically | Access code when passcode authentication is enabled. |
| `RCCC_TIMER_CONTROL_CIDR` | Not set | Required when passcodes are disabled. The permitted control interface IP and prefix, such as `127.0.0.1/32` or `10.42.0.1/24`. |
| `RCCC_TIMER_CONTROL_URL` | `http://10.42.0.1:5006/control` | Address encoded in the ready-screen QR code. Set it to the actual reachable control URL for your installation. |
| `RCCC_TIMER_DATA_DIR` | `data/` under the repository | Directory for the persistent SQLite state and generated access code. |

Restart the server after modifying environment variables. Keep environment files, access codes and the data directory out of version control. If maintaining a Git checkout, ensure its `.gitignore` includes:

```gitignore
.env
.env.*
.venv/
data/
```

## Draw presets

Preset files are stored in `configs/` as YAML. Add a new `.yaml` file to make a preset available in the control page. Its filename determines the displayed preset name.

Included presets:

| Preset | Main countdown | Maximum draw time |
|---|---:|---:|
| League | 90 min | 90 min |
| Bonspiel | 105 min | 120 min |
| Dragonspiel | 105 min | 120 min |

For example, save this as `configs/custom_bonspiel.yaml`:

```yaml
countdown_min: 105
warning_min: 15
max_min: 120
finished_hold_min: 5
total_ends: 8
num_stones: 16
min_per_end: 15
elapsed_min: 0
zero_message: "FINISH THIS END. DO NOT START ANOTHER."
max_message: "STOP NOW. ENDS IN PROGRESS DO NOT COUNT."
```

This gives players a 105-minute main countdown, a 15-minute final-end window, and a five-minute final-message hold before the ready screen returns.

### Configuration options

All timing values are in minutes unless otherwise specified.

| Option | Default | Description |
|---|---:|---|
| `countdown_min` | 105 | Initial main countdown. |
| `warning_min` | 15 | Time remaining below which the display turns yellow. |
| `max_min` | `null` | Total time limit from the start of the draw. When set, must be at least the main countdown. |
| `finished_hold_min` | 10 | How long the maximum-time message remains visible before returning to idle. Use 0 for immediate return or `null` to hold indefinitely. |
| `elapsed_min` | 0 | Time already elapsed at the start, used when starting late. |
| `min_per_end` | 15 | Expected time per end, used for pacing. |
| `total_ends` | 8 | Number of numbered end progress segments. |
| `num_stones` | 16 | Total stones per end; must be an even number. |
| `progress_update_percentage` | 5 | Percentage step used for end progress updates. |
| `zero_message` | FINISH THIS END | Message at the end of the main countdown. |
| `max_message` | TIME'S UP | Message when the maximum draw time is reached. |

If `max_min` is omitted or set to `null`, the timer counts up indefinitely after the main countdown expires. If `max_min` equals `countdown_min`, it displays the final message immediately at the main countdown deadline. The final-message hold only applies when a maximum has been configured.

The pacing indicators show the number of ends and stones expected to have been played based on elapsed time; they do not measure actual gameplay.

## OBS integration

Add a **Browser Source** in OBS and set the URL to the timer's overlay page.

- Same computer: `http://127.0.0.1:5006/overlay`
- Networked computer: `http://192.168.1.50:5006/overlay` (replace with the timer host's reachable address, including its private VPN address if applicable)

Suggested initial settings:

| Setting | Value |
|---|---|
| Width | 500 px |
| Height | 150 px |
| FPS | 5 |

The overlay is transparent outside the timer panel, hidden while idle, and displays countdown, warning and final-end information. It does not require a volunteer passcode because it cannot modify the timer. Multiple OBS computers can use the same overlay URL.

If OBS is on a different computer, the server must listen on a reachable interface and the firewall must permit that connection. Keep the timer off the public internet.

## Dedicated Raspberry Pi installation

For a permanently installed timer, use systemd to start the server at boot and Chromium in kiosk mode for the display. These steps are for the administrator setting up the Pi, not for day-to-day volunteers.

### 1. Install the application

Install Raspberry Pi OS Desktop, Python 3, Python's virtual environment support, Chromium and curl. Copy the repository into `/opt/rccc-timer` (or choose another location and update the paths below).

Create a dedicated unprivileged service account once:

```bash
sudo useradd --system --no-create-home --shell /usr/sbin/nologin rccc-timer
sudo mkdir -p /opt/rccc-timer
# Copy the repository files into /opt/rccc-timer before proceeding.
cd /opt/rccc-timer

sudo python3 -m venv .venv
sudo .venv/bin/python -m pip install -r requirements.txt
```

Ensure the service user can read the application and its configuration files.

### 2. Configure the operating mode

Create a private environment file:

```bash
sudo touch /etc/rccc-timer.env
sudo chown root:root /etc/rccc-timer.env
sudo chmod 600 /etc/rccc-timer.env
sudoedit /etc/rccc-timer.env
```

Copy the appropriate environment configuration from **Access modes** into this file. If using a hotspot, configure the fixed hotspot address and network restrictions before starting the service.

### 3. Enable automatic startup

The repository includes a systemd service template at `deploy/timer.service`. Ensure that its `[Service]` section includes the following settings, replacing any existing `ExecStart` line rather than adding a second one:

```ini
WorkingDirectory=/opt/rccc-timer
Environment=RCCC_TIMER_DATA_DIR=/var/lib/rccc-timer
EnvironmentFile=/etc/rccc-timer.env
ExecStart=/opt/rccc-timer/.venv/bin/python -m uvicorn app:create_app --factory --host 0.0.0.0 --port 5006 --workers 1 --no-proxy-headers
```

For a completely local-only setup, change `--host 0.0.0.0` to `--host 127.0.0.1`.

Retain the template's other settings, including the dedicated service user, state directory, restart policy and filesystem restrictions. Install and enable it:

```bash
sudo cp deploy/timer.service /etc/systemd/system/rccc-timer.service
sudo systemctl daemon-reload
sudo systemctl enable --now rccc-timer
sudo systemctl status rccc-timer
```

If using a generated access code in passcode mode, retrieve it from the service's data directory:

```bash
sudo cat /var/lib/rccc-timer/control-key.txt
```

After changes to `/etc/rccc-timer.env`, restart the service:

```bash
sudo systemctl restart rccc-timer
```

After changes to the service template, copy the updated file to `/etc/systemd/system/rccc-timer.service` and run `sudo systemctl daemon-reload` before restarting.

### 4. Start the fullscreen display automatically

Connect the monitor to the Pi via HDMI. Configure the Pi's graphical desktop to log in automatically, disable screen blanking and add the following command to its desktop session's autostart configuration:

```bash
/opt/rccc-timer/deploy/kiosk.sh
```

The included script waits for the timer server, opens Chromium in fullscreen on the local display page, and relaunches Chromium if it exits. It must run as the graphical desktop user, not as the backend service account. Desktop autostart configuration differs by Raspberry Pi OS version.

### 5. Network configuration

For remote control with an independent Wi-Fi hotspot, the Pi can connect to a private wired network for OBS while its built-in Wi-Fi broadcasts the hotspot. If wired connectivity is unavailable, a second Wi-Fi adapter supporting Linux and access-point mode can provide a separate network connection.

In either case, assign a stable hotspot IP, configure DHCP for volunteer phones, and restrict which services are reachable on each interface. Do not bridge the volunteer hotspot into a private infrastructure network. The application does not require or configure a VPN; a private VPN such as a Headscale-managed network may be used for remote read-only overlay access if connectivity is available.

## Persistent state and recovery

The timer stores its active draw configuration and timing state in SQLite. If the server restarts during a draw, it recalculates elapsed time based on the saved timestamp. Paused draws remain paused. Accurate system time is important, especially after power loss; use time synchronization or a hardware real-time clock where appropriate.

If network connectivity is temporarily lost, browser displays can continue estimating the countdown and flag the disconnected state. Controls are disabled while disconnected. The backend remains authoritative.

Do not delete the SQLite database during an active draw. Deleting it while the server is stopped resets the saved draw state, but does not remove preset files or the separately stored access code.

## Troubleshooting

| Symptom | Check |
|---|---|
| Phone cannot open the control page | Confirm the phone is on the correct network, the host is reachable, port 5006 is permitted, and the server uses the network binding rather than localhost-only binding. |
| Phone can open the page but cannot control the timer | Check the access code or, in hotspot mode, the configured `RCCC_TIMER_CONTROL_CIDR` and actual connection. |
| QR code does not open the right page | Check `RCCC_TIMER_CONTROL_URL`; restart the server after updating it. |
| Display remains idle after starting a draw | Open `/api/state` on the timer host and check whether the backend reports a running draw. Check the browser console if it does. |
| OBS overlay is invisible | The overlay intentionally hides while idle. Check the source URL, connectivity and active timer state. |
| Server does not start on the Pi | Run `sudo journalctl -u rccc-timer -n 50 --no-pager` to view service errors. |

The application is designed for private, trusted networks. It does not provide public-facing TLS termination, individual account management or internet-exposure protections. Do not expose it publicly without separately implementing appropriate authentication, HTTPS and network security.

## Development and testing

From the repository root, activate the virtual environment and install development dependencies:

```bash
source .venv/bin/activate
python -m pip install -r requirements-dev.txt
```

Run the backend tests:

```bash
python -m pytest -v tests
```

Run the frontend calculation parity tests (requires Node.js 22 or newer):

```bash
node tests/test_frontend.mjs
```

Check the launch and deployment script syntax:

```bash
bash -n run-local.sh
sh -n deploy/kiosk.sh
```

GitHub Actions runs these checks automatically on pull requests and pushes to `main`.

## License

Apache License 2.0. See [LICENSE](LICENSE).
