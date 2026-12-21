# PlutoMesh

[Русская версия](README.ru.md) · [Local dashboard](http://127.0.0.1:8765)

PlutoMesh is an experimental Windows client for Meshtastic networks. It uses a PlutoSDR Nano for LoRa reception and transmission, with a browser interface for group chat, a live node map and optional ONEmesh MQTT access. The interface is available in English and Russian.

**Radio reception has been tested with live traffic. Independent over-the-air TX reception is still unverified.** Seeing your own MQTT upload on the map only confirms the internet path.

## Quick start

1. Install 64-bit Python 3.15 with pip and [Analog Devices libiio 1.0 for Windows](https://github.com/analogdevicesinc/libiio/releases). For USB, install the [PlutoSDR drivers](https://github.com/analogdevicesinc/plutosdr-m2k-drivers-win/releases).
2. Download and extract the [source archive](https://github.com/MagmaT2/PlutoMesh/archive/refs/heads/main.zip). Run `setup.cmd` once. It installs pinned Python packages in `vendor` and adjusts the Windows C runtime lookup in the local pylibiio copy.
3. Run `PlutoMesh.cmd`. Open **Настройки → Язык / Language → English** or use [the English interface](http://127.0.0.1:8765/?lang=en). Switching language reloads the page and resets TX permission.
4. Connect an RX antenna, select `usb:` and click **Connect**. For network access use an IIO URI such as `ip:192.168.2.1`. Run `iio_info -S usb` to list USB devices.
5. Stop the local server with Ctrl+C in its console or run `Stop-PlutoMesh.cmd`. Closing the browser alone leaves the receiver running.

Without a radio, select **Russia · All cities** to read the national MQTT feed. This connects to the public broker. Radio transmission remains disabled.

## Radio and map

The [Yekaterinburg profile](https://meshekb.ru/) uses RU slot 1, 868.825 MHz, MediumFast, SF9, 250 kHz, CR 4/5 and the public key `AQ==`. Additional named channels share these parameters. Changing the channel does not retune the radio.

- Hover over a marker to see reported hardware, role, position and telemetry. Purple means the role has not arrived yet. Click your four-character ID to open your profile.
- Enter altitude in whole metres above sea level and click **Save**. Leave it blank to omit altitude. Saving changes only the local profile. **Announce node** sends the name and **Send position** separately shares coordinates and altitude.
- Before enabling TX, check your antenna, frequency, power and local operating rules. Gain is in dB, not dBm. The client does not implement channel activity detection, duty-cycle enforcement, routing, retries or direct messages.

## MQTT and privacy

[ONEmesh](https://map.onemesh.ru/mqtt.html) uses public access credentials and unencrypted MQTT on port 1883. The city subscription is `msh/RU/EKB/#`. The national subscription is `msh/RU/#`. **OK to MQTT** permits gateway forwarding. **Publish my packets to MQTT** additionally uploads your own new city transmissions directly after radio TX. Both permissions start off. Treat messages and positions as public. OpenStreetMap tiles require internet access.

The server listens on localhost. Chat and TX history live in memory. The node ID, last known roles and altitude stay in ignored local files. Theme and language are browser preferences. Never include these files or real chat logs in bug reports.

## Development

Run `python test_mesh.py` for offline packet and settings tests. With the server running, Edge and Playwright installed, run `python ui_test.py` for browser checks. These tests do not transmit over radio.

Independent project using [pyadi-iio](https://github.com/analogdevicesinc/pyadi-iio), [lora-phy](https://pypi.org/project/lora-phy/), [Meshtastic protobufs](https://github.com/meshtastic/protobufs) and [Leaflet](third_party/Leaflet-LICENSE.txt). Map data © [OpenStreetMap contributors](https://www.openstreetmap.org/copyright).

## License

PlutoMesh is licensed under the [GNU General Public License, version 3 only](LICENSE) (`GPL-3.0-only`). Third-party components retain their own licenses, including [Leaflet](third_party/Leaflet-LICENSE.txt).
