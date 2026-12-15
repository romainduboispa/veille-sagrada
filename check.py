"""Veille des places Sagrada Familia (31/12/2026, 01/01/2027, 02/01/2027).
Ouvre la page de réservation dans un Chromium headless, lit le calendrier,
passe au mois suivant, et envoie une notification ntfy si une date se libère.
"""
import asyncio
import os
import sys
import urllib.request

from playwright.async_api import async_playwright

URL = "https://tickets.sagradafamilia.org/en/1-individual/4375-sagrada-familia"
TOPIC = os.environ["NTFY_TOPIC"]

# Même logique que le script Tampermonkey, exécutée dans la page.
JS = r"""
async () => {
  const CIBLES = {
    'December 2026': ['31/12/2026'],
    'January 2027':  ['01/01/2027', '02/01/2027','08/01/2027'],
  };
  const sleep = ms => new Promise(r => setTimeout(r, ms));
  const visibles = sel => [...document.querySelectorAll(sel)].filter(e => {
    const m = e.closest('[data-visible]');
    return !m || m.getAttribute('data-visible') === 'true';
  });
  const moisAffiche = () => visibles('.CalendarMonth_caption').map(e => e.textContent.trim()).join(' ');
  async function attendre(cond, max = 15000) {
    const t0 = Date.now();
    while (Date.now() - t0 < max) { if (cond()) return true; await sleep(300); }
    return false;
  }
  function dispo(id) {
    const d = visibles(`div[data-date-id="${id}"]`)[0];
    if (!d) return null;
    const td = d.closest('td');
    return !d.querySelector('.no-availability') && td?.getAttribute('aria-disabled') !== 'true';
  }
  function suivant() {
    const b = document.querySelector('[aria-label*="next month" i]') ||
      [...document.querySelectorAll('svg.DayPickerNavigation_svg__horizontal')].pop()
        ?.closest('[role="button"], button');
    b?.click();
  }
  async function lireMois(nom) {
    if (!await attendre(() => moisAffiche().includes(nom))) return {};
    await attendre(() => visibles('.no-availability').length > 0, 8000);
    await sleep(1500);
    const r = {};
    for (const id of CIBLES[nom]) r[id] = dispo(id);
    return r;
  }
  await attendre(() => document.querySelector('.CalendarMonth_caption'), 30000);
  const res = {};
  if (moisAffiche().includes('December 2026')) {
    Object.assign(res, await lireMois('December 2026'));
    suivant();
  }
  Object.assign(res, await lireMois('January 2027'));
  return { mois: moisAffiche(), res };
}
"""


def notifier(message: str) -> None:
    req = urllib.request.Request(
        f"https://ntfy.sh/{TOPIC}",
        data=message.encode("utf-8"),
        headers={"Title": "Sagrada Familia", "Priority": "urgent"},
        method="POST",
    )
    urllib.request.urlopen(req, timeout=15)


async def main() -> int:
    async with async_playwright() as p:
        browser = await p.chromium.launch()
        page = await browser.new_page(
            locale="en-GB",
            timezone_id="Europe/Madrid",
            user_agent=(
                "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
                "(KHTML, like Gecko) Chrome/131.0 Safari/537.36"
            ),
        )
        await page.goto(URL, wait_until="domcontentloaded", timeout=60000)
        try:
            # "attached" : le calendrier garde des mois cachés (invisibles) avant le mois affiché,
            # attendre la visibilité du premier élément trouvé échouait.
            await page.wait_for_selector("div[data-date-id]", state="attached", timeout=45000)
        except Exception:
            # Diagnostic : capture d'écran + HTML pour voir ce que GitHub reçoit
            await page.screenshot(path="debug.png", full_page=True)
            with open("debug.html", "w", encoding="utf-8") as f:
                f.write(await page.content())
            print("ATTENTION : calendrier jamais affiché. Titre de la page :", await page.title())
            await browser.close()
            return 1
        out = await page.evaluate(JS)
        await browser.close()

    res = out.get("res", {})
    print("Mois affiché :", out.get("mois"), "| Résultat :", res)

    if not res or any(v is None for v in res.values()):
        print("ATTENTION : calendrier non lu ou date introuvable (blocage ou page modifiée ?)")
        return 1

    libres = [k for k, v in res.items() if v is True]
    if libres:
        notifier(f" GIT - Place dispo le {', '.join(libres)} -> {URL}")
        print("Notification envoyée :", libres)
    return 0


if __name__ == "__main__":
    sys.exit(asyncio.run(main()))
