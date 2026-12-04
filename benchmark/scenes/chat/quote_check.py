"""Find each stored direct quotation in its public source text."""

from concurrent.futures import ThreadPoolExecutor
from hashlib import sha256
from html.parser import HTMLParser
import json
from pathlib import Path
from subprocess import run
from urllib.request import Request, urlopen


SCENE = Path(__file__).resolve().parent
ROOT = SCENE.parents[2]
OUTPUT = ROOT / "results" / "scenes" / "chat" / "quote-check.json"


class VisibleText(HTMLParser):
    BLOCKS = {
        "article", "blockquote", "br", "dd", "div", "dt", "figcaption", "h1",
        "h2", "h3", "h4", "li", "main", "p", "pre", "section", "td", "th", "tr",
    }
    HIDDEN = {"script", "style", "template"}

    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.parts = []
        self.hidden = set()

    def handle_starttag(self, tag, attrs):
        if tag in self.HIDDEN:
            self.hidden.add(tag)
        elif tag in self.BLOCKS and not self.hidden:
            self.parts.append(" ")

    def handle_endtag(self, tag):
        self.hidden.discard(tag)
        if tag in self.BLOCKS and not self.hidden:
            self.parts.append(" ")

    def handle_data(self, data):
        if not self.hidden:
            self.parts.append(data)


def normalize(text):
    return " ".join(text.split())


def fetch_curl(url):
    response = run(["curl", "--silent", "--show-error", "--fail", "--location",
                    "--max-time", "12", "--retry", "1",
                    "--write-out", "%{stderr}%{content_type}\n%{url_effective}", url],
                   capture_output=True, check=False)
    if response.returncode:
        raise OSError(response.stderr.decode("utf-8", errors="replace").strip())
    media_type, final_url = response.stderr.decode("utf-8").splitlines()[-2:]
    return response.stdout, media_type, final_url


def fetch_urllib(url):
    request = Request(url, headers={"User-Agent": "Mozilla/5.0"})
    with urlopen(request, timeout=9) as response:
        return response.read(), response.headers.get_content_type(), response.geturl()


def fetch(url):
    try:
        raw, media_type, final_url = fetch_urllib(url)
    except (OSError, ValueError) as first_error:
        try:
            raw, media_type, final_url = fetch_curl(url)
        except (OSError, ValueError) as fallback_error:
            return {"error": f"{first_error}\n{fallback_error}"}
    content = raw.decode("utf-8", errors="replace")
    if media_type.startswith("text/html"):
        parser = VisibleText()
        parser.feed(content)
        content = "".join(parser.parts)
    return {"text": normalize(content), "final_url": final_url,
            "sha256": sha256(raw).hexdigest()}


def quotations():
    for card in sorted((SCENE / "review" / "articles").glob("*.json")):
        record = json.loads(card.read_text(encoding="utf-8"))
        for field, entry in record["basis"].items():
            if "quote" in entry:
                yield card.stem, field, entry["quote"], entry.get("url", record["document"]["url"])
    vectors = json.loads((SCENE / "permissions" / "environments.json").read_text(encoding="utf-8"))
    for key, entry in vectors["refs"].items():
        yield f"permissions:{key}", "quote", entry["quote"], entry["url"]


def audit(entry, source):
    card, field, quote, url = entry
    row = {"card": card, "field": field, "quote": quote, "url": url, "found": False, "context": None}
    if "error" in source:
        return dict(row, error=source["error"])
    original = source["text"]
    target = normalize(quote)
    offset = original.find(target) if target else -1
    if offset >= 0:
        start = max(0, offset - 22)
        end = offset + len(target) + 22
        row.update(found=True, context=original[start:end].strip())
    return dict(row, final_url=source["final_url"], sha256=source["sha256"])


def main():
    entries = list(quotations())
    urls = dict.fromkeys(entry[3] for entry in entries)
    with ThreadPoolExecutor(max_workers=8) as pool:
        originals = dict(zip(urls, pool.map(fetch, urls)))
    results = [audit(entry, originals[entry[3]]) for entry in entries]
    OUTPUT.parent.mkdir(parents=True, exist_ok=True)
    OUTPUT.write_text(json.dumps(results, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    found = sum(row["found"] for row in results)
    print(f"{found}/{len(results)} quotations found")
    for row in results:
        if not row["found"]:
            print(row["card"], row["quote"], row.get("error", "exact text absent"))
    return int(found != len(results))


if __name__ == "__main__":
    raise SystemExit(main())
