# groundfault-gui

The desktop and browser front end of [groundfault](https://github.com/Ce1ectric/groundfault): every function of the
notebooks – evaluate a recording, evaluate a campaign, the forecast without an earth fault (V3) and with the network
model (V4 to V7), evolving faults and saturated sensors – without a notebook. It has the look and feel of
`groundinsight-gui`, so that the packages of the ground family look and work alike.

The GUI runs on this computer only (`127.0.0.1`) and reads the campaign folders where they are: measurement data is
not uploaded anywhere.

## Installation

The GUI is released with the library under the same version. Neither is on PyPI; install both in one call:

```bash
pip install "groundfault[all] @ git+https://github.com/Ce1ectric/groundfault" \
            "groundfault-gui @ git+https://github.com/Ce1ectric/groundfault#subdirectory=gui"
```

Python 3.11 or newer (NiceGUI 4.0). For a desktop window instead of a browser tab add the extra `native`.

## Start

```bash
groundfault-gui                       # opens the browser; the start page asks for the work folder
groundfault-gui --folder ~/Erdschluss # starts with this work folder
groundfault-gui --demo                # creates the demo campaign in ~/groundfault-demo and opens it
groundfault-gui --native              # a desktop window (pywebview)
```

`python -m groundfault_gui --help` lists all options.

## Development

```bash
pip install -e ".[all]" -e "./gui[test]"     # from the repository root
cd gui && python -m pytest                    # NiceGUI's simulated user; browser tests with Playwright
```

The test plan `TESTPLAN.md` lists every case with the test that checks it.
