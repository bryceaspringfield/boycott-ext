# Boycott extensions

BDS Boycott Helper and Union Boycott Helper mark listed sites and products in Firefox and Chrome.

## Screenshots

![BDS Boycott Helper's searchable list of targets with sources](docs/images/bds-list.png)

![Union Boycott Helper's searchable AFL-CIO list with sources](docs/images/union-list.png)

## Features

- Show toolbar badges and dismissible banners for supported matches, with sources and alternatives when available.
- Label or hide matching search results. Blur matching product cards and let users reveal them.
- On the BDS build, enable optional banners for pressure and divestment targets or include AFSC's full divestment database.
- Match sites and products in the browser using the bundled lists.

## List sources

| Extension | Sources |
| --- | --- |
| BDS Boycott Helper | [BDS boycott guide](https://bdsmovement.net/Guide-to-BDS-Boycott), [AFSC Investigate](https://investigate.afsc.org/divest), and locally maintained organization lists |
| Union Boycott Helper | [AFL-CIO boycott list](https://aflcio.org/boycott) |

## Build and load

```bash
python3 20_extension/code/build.py
```

- In Firefox, open `about:debugging#/runtime/this-firefox` and load the `manifest.json` in `20_extension/output/bds-firefox/` or `20_extension/output/labor-firefox/`.
- In Chrome, open `chrome://extensions`, enable **Developer mode**, and load `20_extension/output/bds-chrome/` or `20_extension/output/labor-chrome/` as an unpacked extension.

## Layout

| Path | Contents |
| --- | --- |
| [`00_common/input/`](00_common/input/) | Brand, domain, and organization lists |
| [`10_lists/`](10_lists/) | List refresh scripts and saved source lists |
| [`20_extension/code/`](20_extension/code/) | Shared extension, build script, and browser tests |

Add-on store release requires approval.
