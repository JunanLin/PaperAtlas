import sys

from atlas import __version__

if __name__ == "__main__":
    if "--version" in sys.argv:
        print(f"PaperAtlas {__version__}")
    elif "--network-test" in sys.argv:
        import traceback

        import requests

        for url in (
            "https://api.deepseek.com/models",
            "https://rss.arxiv.org/rss/quant-ph",
            "https://rss.arxiv.org/rss/cs.LG",
            "https://rss.arxiv.org/rss/cs.AI",
            "https://rss.arxiv.org/rss/q-bio.BM",
            "https://api.biorxiv.org/details/biorxiv/2025-12-01/2025-12-01/0",
            "https://api.openalex.org/works?per_page=1",
        ):
            try:
                print(url, requests.get(url, timeout=10).status_code, flush=True)
            except Exception:
                traceback.print_exc()
    else:
        from atlas.app import main

        main()
