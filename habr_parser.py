import requests
from bs4 import BeautifulSoup
from concurrent.futures import ThreadPoolExecutor, as_completed
from datetime import datetime
import time

# ─────────────────────────────────────────
# Определяем список ключевых слов
# ─────────────────────────────────────────
KEYWORDS = ['дизайн', 'фото', 'web', 'python']


HABR_ALL_URL   = "https://habr.com/ru/all/"
MAX_WORKERS    = 8      
REQUEST_DELAY  = 0.2   

HEADERS = {
    "User-Agent": (
        "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
        "AppleWebKit/537.36 (KHTML, like Gecko) "
        "Chrome/124.0 Safari/537.36"
    ),
    "Accept-Language": "ru,en;q=0.9",
}



def keywords_found(text: str, keywords: list[str]) -> bool:
    """Проверяет, встречается ли хотя бы одно ключевое слово (без учёта регистра)."""
    low = text.lower()
    return any(kw.lower() in low for kw in keywords)


def fetch_html(url: str, delay: float = 0.0) -> str | None:
    
    if delay:
        time.sleep(delay)
    try:
        resp = requests.get(url, headers=HEADERS, timeout=15)
        resp.raise_for_status()
        return resp.text
    except Exception as exc:
        print(f"  [!] Ошибка при загрузке {url}: {exc}")
        return None


def parse_listing(html: str) -> list[dict]:
   
    soup = BeautifulSoup(html, "html.parser")
    articles = []

    for card in soup.select("article.tm-articles-list__item"):
        
        title_tag = card.select_one("a.tm-title__link")
        if not title_tag:
            continue
        title = title_tag.get_text(strip=True)
        href  = title_tag.get("href", "")
        url   = f"https://habr.com{href}" if href.startswith("/") else href

        time_tag = card.select_one("time")
        if time_tag:
            dt_str = time_tag.get("datetime", "")
            try:
                dt = datetime.fromisoformat(dt_str.replace("Z", "+00:00"))
                date_str = dt.strftime("%d.%m.%Y %H:%M")
            except ValueError:
                date_str = time_tag.get_text(strip=True)
        else:
            date_str = "—"

        preview_parts = []
        for sel in [
            ".article-formatted-body",   
            ".tm-article-snippet__lead",  
            ".article-body",              
        ]:
            el = card.select_one(sel)
            if el:
                preview_parts.append(el.get_text(" ", strip=True))

        
        for hub in card.select(".tm-article-snippet__hubs-item"):
            preview_parts.append(hub.get_text(strip=True))

        preview_text = " ".join(preview_parts)

        articles.append({
            "title":        title,
            "url":          url,
            "date":         date_str,
            "preview_text": preview_text,
        })

    return articles


def fetch_article_text(url: str) -> str:

    html = fetch_html(url, delay=REQUEST_DELAY)
    if not html:
        return ""
    soup = BeautifulSoup(html, "html.parser")
    body = soup.select_one("#post-content-body, .article-formatted-body, .post__body")
    return body.get_text(" ", strip=True) if body else ""


def main():
    print("=" * 60)
    print("  Парсер Хабра — поиск по ключевым словам")
    print(f"  Ключевые слова: {KEYWORDS}")
    print("=" * 60)

    print("\n[1/3] Загружаем страницу со свежими статьями…")
    listing_html = fetch_html(HABR_ALL_URL)
    if not listing_html:
        print("Не удалось загрузить страницу листинга. Завершение.")
        return

    articles = parse_listing(listing_html)
    print(f"      Найдено карточек: {len(articles)}")

    preview_matches  = [a for a in articles if keywords_found(
        f"{a['title']} {a['preview_text']}", KEYWORDS)]
    preview_no_match = [a for a in articles if a not in preview_matches]

    print(f"\n[2/3] Быстрый фильтр по preview:")
    print(f"      Прошли фильтр: {len(preview_matches)}, "
          f"требуют проверки полного текста: {len(preview_no_match)}")

    print(f"\n[3/3] Загружаем полные тексты ({len(preview_no_match)} шт.) "
          f"параллельно (workers={MAX_WORKERS})…")

    full_text_matches = []
    if preview_no_match:
        def check_article(art):
            full_text = fetch_article_text(art["url"])
            if keywords_found(full_text, KEYWORDS):
                return art
            return None

        with ThreadPoolExecutor(max_workers=MAX_WORKERS) as executor:
            futures = {executor.submit(check_article, a): a for a in preview_no_match}
            done = 0
            for future in as_completed(futures):
                done += 1
                print(f"  проверено {done}/{len(preview_no_match)}…", end="\r")
                result = future.result()
                if result:
                    full_text_matches.append(result)
        print()  

    
    matched = preview_matches + full_text_matches
    
    url_order = {a["url"]: i for i, a in enumerate(articles)}
    matched.sort(key=lambda a: url_order.get(a["url"], 9999))

    print("\n" + "=" * 60)
    if matched:
        print(f"  Найдено подходящих статей: {len(matched)}\n")
        for art in matched:
            print(f"  {art['date']} – {art['title']} – {art['url']}")
    else:
        print("  По заданным ключевым словам статей не найдено.")
    print("=" * 60)


if __name__ == "__main__":
    main()
