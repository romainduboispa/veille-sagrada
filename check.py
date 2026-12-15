name: veille-sagrada

on:
  schedule:
    - cron: "*/5 * * * *"   # toutes les 5 min (GitHub peut retarder de 5 à 20 min)
  workflow_dispatch:         # bouton "Run workflow" pour tester à la main

jobs:
  check:
    runs-on: ubuntu-latest
    timeout-minutes: 6
    steps:
      - uses: actions/checkout@v4

      - uses: actions/setup-python@v5
        with:
          python-version: "3.12"

      - name: Installer Playwright + Chromium
        run: |
          pip install playwright
          playwright install --with-deps chromium

      - name: Vérifier les disponibilités
        env:
          NTFY_TOPIC: ${{ secrets.NTFY_TOPIC }}
        run: python check.py

      - name: Sauver le diagnostic en cas d'échec
        if: failure()
        uses: actions/upload-artifact@v4
        with:
          name: debug
          path: |
            debug.png
            debug.html
          if-no-files-found: ignore
