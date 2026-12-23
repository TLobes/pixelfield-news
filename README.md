# pixelfield-news

The daily news edition for PixelField (format `pixelfield.news/1`), published to GitHub Pages:

    https://tlobes.github.io/pixelfield-news/global/YYYY-MM-DD.json
    https://tlobes.github.io/pixelfield-news/index.json

`build_edition.py` runs once a day (`.github/workflows/news.yml`): headlines from public feeds, heavy stories skipped, one small sitcom scene per story. Only the headline, a link and a one-line summary are stored. With the repository secret `ANTHROPIC_API_KEY` set, Claude writes the scenes on the server; without it a keyword table does. The app only downloads the file.
