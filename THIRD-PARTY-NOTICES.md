# Fremde Bestandteile

Flexano liefert einige fremde Bausteine mit. Ihre Lizenzen gelten für diese Teile:

| Baustein | Ort | Lizenz |
|---|---|---|
| three.js r160 (3D-Ansicht, 3D-Werkstatt inkl. Exporter) | `flexano/web/vendor/three/` | MIT – © 2010–2023 Three.js Authors |
| fflate (in three.js-Addons) | `flexano/web/vendor/three/addons/libs/` | MIT – © 2023 Arjun Barrett |
| Lucide Icons (Symbole) | `flexano/web/vendor/icons.svg`, Widget-Symbole der Android-App | ISC – © Lucide Contributors |
| OkHttp / Okio (Android-App) | in `Flexano-Android-….apk` | Apache 2.0 – © Square, Inc. |
| ZXing + zxing-android-embedded (QR-Scanner der Android-App) | in `Flexano-Android-….apk` | Apache 2.0 – © ZXing authors, JourneyApps |
| AndroidX (core, activity, webkit) und Kotlin-Standardbibliothek | in `Flexano-Android-….apk` | Apache 2.0 – © The Android Open Source Project, JetBrains |
| Inno Setup (Installationsprogramm des Windows-Setups) | in `Flexano-Setup-….exe` | Inno Setup License (frei, auch kommerziell) – © Jordan Russell, Martijn Laan |

Wird nicht mitgeliefert, sondern bei Bedarf geladen:
- WeSpeaker-Stimmmodell (Stimmerkennung) – CC BY 4.0, WeNet Open Source Community
- Python-Pakete aus `requirements.txt` (Versionen in `constraints.txt`) – werden unverändert über pip aus PyPI installiert, jeweils
  mit eigener Lizenz. Geprüft für 2.0.0: alle frei nutzbar, auch kommerziell – MIT, BSD, Apache 2.0, ISC, PSF, MPL 2.0 (certifi)
  und LGPL 3.0 (pynput, nur als eigenständiges Paket geladen). `imageio-ffmpeg` bringt ein FFmpeg-Programm mit (LGPL/GPL,
  wird als eigenes Programm aufgerufen, nicht eingebunden).
- Python selbst (PSF-Lizenz) – das Windows-Setup lädt es bei Bedarf von python.org
- Chromium für Playwright (BSD u. a.) – wird bei Bedarf von Playwright geladen
- Optionale Stimmen und Modelle (z. B. Piper-Stimmen, Edge-Stimmen) – lädt jeder Nutzer selbst, mit den Bedingungen des jeweiligen Anbieters
- Optionale Sprachpakete, nur auf Knopfdruck installiert und nicht mitgeliefert: `faster-whisper` (MIT), `piper-tts`
  (neuere Versionen GPL 3.0; jede Piper-Stimme hat ihre eigene Lizenz, siehe Hugging Face `rhasspy/piper-voices`) und `edge-tts`
  (LGPL 3.0; nutzt einen inoffiziellen Microsoft-Dienst – nur für den privaten Gebrauch gedacht, in kommerziellen Angeboten
  stattdessen eine andere Stimme verwenden)

## Marken

Telegram, Discord, Signal, Matrix, Slack, Claude, ChatGPT/OpenAI, Gemini, NVIDIA, Groq, Microsoft Edge, ElevenLabs,
Deepgram, Ollama, Hermes Agent (Nous Research), OpenClaw, ClawHub, Notion, GitHub, Netlify, Meshy, Google, Amazon Fire TV,
Prime Video, Netflix, YouTube, Disney+, Spotify, ZDF, ARD, Home Assistant, Raspberry Pi, WhatsApp, Tailscale, Cloudflare,
Android, Google Play und andere genannte Namen sind Marken ihrer jeweiligen Inhaber. Sie werden nur genannt, um zu zeigen,
womit Flexano zusammenarbeitet oder woher man Daten übernehmen kann. Flexano ist mit keinem dieser Unternehmen verbunden und wird von ihnen nicht unterstützt.

Name und Logo „Flexano“ sind eigene Werke des Flexano-Projekts (MIT-Lizenz wie der übrige Code).

## Lizenztexte

### three.js

```
The MIT License

Copyright © 2010-2023 Three.js Authors

Permission is hereby granted, free of charge, to any person obtaining a copy
of this software and associated documentation files (the "Software"), to deal
in the Software without restriction, including without limitation the rights
to use, copy, modify, merge, publish, distribute, sublicense, and/or sell
copies of the Software, and to permit persons to whom the Software is
furnished to do so, subject to the following conditions:

The above copyright notice and this permission notice shall be included in
all copies or substantial portions of the Software.

THE SOFTWARE IS PROVIDED "AS IS", WITHOUT WARRANTY OF ANY KIND, EXPRESS OR
IMPLIED, INCLUDING BUT NOT LIMITED TO THE WARRANTIES OF MERCHANTABILITY,
FITNESS FOR A PARTICULAR PURPOSE AND NONINFRINGEMENT. IN NO EVENT SHALL THE
AUTHORS OR COPYRIGHT HOLDERS BE LIABLE FOR ANY CLAIM, DAMAGES OR OTHER
LIABILITY, WHETHER IN AN ACTION OF CONTRACT, TORT OR OTHERWISE, ARISING FROM,
OUT OF OR IN CONNECTION WITH THE SOFTWARE OR THE USE OR OTHER DEALINGS IN
THE SOFTWARE.
```

### fflate

```
MIT License

Copyright (c) 2023 Arjun Barrett

Permission is hereby granted, free of charge, to any person obtaining a copy
of this software and associated documentation files (the "Software"), to deal
in the Software without restriction, including without limitation the rights
to use, copy, modify, merge, publish, distribute, sublicense, and/or sell
copies of the Software, and to permit persons to whom the Software is
furnished to do so, subject to the following conditions:

The above copyright notice and this permission notice shall be included in
all copies or substantial portions of the Software.

THE SOFTWARE IS PROVIDED "AS IS", WITHOUT WARRANTY OF ANY KIND, EXPRESS OR
IMPLIED, INCLUDING BUT NOT LIMITED TO THE WARRANTIES OF MERCHANTABILITY,
FITNESS FOR A PARTICULAR PURPOSE AND NONINFRINGEMENT. IN NO EVENT SHALL THE
AUTHORS OR COPYRIGHT HOLDERS BE LIABLE FOR ANY CLAIM, DAMAGES OR OTHER
LIABILITY, WHETHER IN AN ACTION OF CONTRACT, TORT OR OTHERWISE, ARISING FROM,
OUT OF OR IN CONNECTION WITH THE SOFTWARE OR THE USE OR OTHER DEALINGS IN
THE SOFTWARE.
```

### Lucide Icons

```
ISC License

Copyright (c) for portions of Lucide are held by Cole Bemis 2013-2022 as part of Feather (MIT).
All other copyright (c) for Lucide are held by Lucide Contributors 2022.

Permission to use, copy, modify, and/or distribute this software for any
purpose with or without fee is hereby granted, provided that the above
copyright notice and this permission notice appear in all copies.

THE SOFTWARE IS PROVIDED "AS IS" AND THE AUTHOR DISCLAIMS ALL WARRANTIES
WITH REGARD TO THIS SOFTWARE INCLUDING ALL IMPLIED WARRANTIES OF
MERCHANTABILITY AND FITNESS. IN NO EVENT SHALL THE AUTHOR BE LIABLE FOR
ANY SPECIAL, DIRECT, INDIRECT, OR CONSEQUENTIAL DAMAGES OR ANY DAMAGES
WHATSOEVER RESULTING FROM LOSS OF USE, DATA OR PROFITS, WHETHER IN AN
ACTION OF CONTRACT, NEGLIGENCE OR OTHER TORTIOUS ACTION, ARISING OUT OF
OR IN CONNECTION WITH THE USE OR PERFORMANCE OF THIS SOFTWARE.
```

Teile von Lucide stammen aus Feather:

```
The MIT License (MIT)

Copyright (c) 2013-2023 Cole Bemis

Permission is hereby granted, free of charge, to any person obtaining a copy
of this software and associated documentation files (the "Software"), to deal
in the Software without restriction, including without limitation the rights
to use, copy, modify, merge, publish, distribute, sublicense, and/or sell
copies of the Software, and to permit persons to whom the Software is
furnished to do so, subject to the following conditions:

The above copyright notice and this permission notice shall be included in
all copies or substantial portions of the Software.

THE SOFTWARE IS PROVIDED "AS IS", WITHOUT WARRANTY OF ANY KIND, EXPRESS OR
IMPLIED, INCLUDING BUT NOT LIMITED TO THE WARRANTIES OF MERCHANTABILITY,
FITNESS FOR A PARTICULAR PURPOSE AND NONINFRINGEMENT. IN NO EVENT SHALL THE
AUTHORS OR COPYRIGHT HOLDERS BE LIABLE FOR ANY CLAIM, DAMAGES OR OTHER
LIABILITY, WHETHER IN AN ACTION OF CONTRACT, TORT OR OTHERWISE, ARISING FROM,
OUT OF OR IN CONNECTION WITH THE SOFTWARE OR THE USE OR OTHER DEALINGS IN
THE SOFTWARE.
```

### Apache License 2.0 (OkHttp, Okio, ZXing, AndroidX, Kotlin)

Volltext: https://www.apache.org/licenses/LICENSE-2.0 – die Bausteine werden unverändert benutzt.

### WeSpeaker-Stimmmodell (wird bei Bedarf geladen)

Creative Commons Attribution 4.0 International (CC BY 4.0), WeNet Open Source Community –
https://creativecommons.org/licenses/by/4.0/ · https://github.com/wenet-e2e/wespeaker

