# obsidian-page

A pure-Python static site generator for an [Obsidian](https://obsidian.md)
markdown vault. It reproduces the URLs, indexes, RSS feed, and mustache themes
of [org-page](https://github.com/erichlf/org-page) without requiring Emacs,
pandoc, or Node at runtime.

## Install

```sh
pip install "obsidian-page @ git+https://github.com/erichlf/obsidian-page.git"
```

Python 3.11 or newer is required. For local development:

```sh
uv sync
uv run obsidian-page --help
```

## Quick start

```sh
obsidian-page new-site my-site
cd my-site
obsidian-page preview
obsidian-page build -o public
```

`preview` builds into a temporary directory and serves it on
<http://127.0.0.1:8000/>. `build` writes the same files to `public/`.

## Vault layout

```text
my-site/
  site.toml
  index.md
  about.md
  blog/
    My Post.md
  recipes/
    Soup.md
  assets/
```

Every `.md` file is a page unless it has `share: false` or is the root
`README.md`. `index.md` publishes to `/` and `about.md` to `/about/`. Other
pages use `category` as their top directory and their `permalink` as the
output path.

Frontmatter:

```yaml
---
share: true
title: My Post
author: Erich L Foster
email: erichlf AT gmail DOT com
date: 2026-12-13
tags:
  - emacs
  - org-mode
category: blog
permalink: /blog/2026/12/13/my-post/
updated: 2026-12-13
description: Optional summary for RSS and meta tags.
keywords: emacs, org-mode
toc: false
---
```

`date` and `updated` accept `YYYY-MM-DD`, optionally followed by a weekday.
`permalink` is required for existing pages; `obsidian-page new` fills it in
from the category template. `share` defaults to true. `updated` falls back to
the file's last git change.

Markdown is CommonMark rendered with `markdown-it-py`. Obsidian `[[wikilinks]]`,
`![[embeds]]`, `==highlight==`, `%%comments%%`, callouts, and fenced code are
supported. Fenced code becomes `<pre class="src src-LANG">` so the org-page
themes keep styling it.

## Configuration

`site.toml` lives at the vault root:

```toml
[site]
title = "That Stuff I Found Along the Way"
domain = "https://example.github.io"
author = "Erich L Foster"
email = "erichlf AT gmail DOT com"
theme = "mdo"
default_category = "blog"
timezone = "America/New_York"

[git]
source_branch = "source"
html_branch = "main"
remote = "origin"
message = "Update published html files, committed by obsidian-page."
push = false

[comments]
disqus = ""

[categories.blog]
uri_template = "/blog/%y/%m/%d/%t/"
category_index = true
show_meta = true
show_comment = true

[categories.recipes]
uri_template = "/recipes/%t/"
category_index = true
show_meta = true
show_comment = true

[categories.index]
uri_template = "/"
category_index = false

[categories.about]
uri_template = "/about/"
category_index = false
```

`uri_template` tokens are `%y` (four-digit year), `%m`, `%d`, `%t` (title
slug), and `%f` (file name). The bundled themes are `emacs_love`, `kactus`,
`kd_mdo`, `mdo`, `obsidian`, `phaer`, and `wy`.

The `mdo` theme has a light/dark toggle fixed in the bottom-right corner. It
defaults to light, stores the visitor's choice in the browser, and needs no
rebuild.

### Comments

The `mdo`, `kd_mdo`, `obsidian`, `kactus`, and `emacs_love` themes support
Disqus and [giscus](https://giscus.app). Leave `disqus` empty to disable it.
For giscus, enable Discussions on the repository and install the
[giscus app](https://github.com/apps/giscus), then add:

```toml
[comments.giscus]
repo = "owner/repo"
repo_id = "R_kgDO..."
category = "Announcements"
category_id = "DIC_kwDO..."
```

`repo_id`, `category`, and `category_id` are required. Optional keys are
`mapping` (default `pathname`), `strict`, `reactions_enabled`, `emit_metadata`,
`input_position`, `theme`, `lang`, and `loading`. Get the IDs from
<https://giscus.app>.

## Commands

| Command | Purpose |
| --- | --- |
| `obsidian-page build [vault] [-o DIR] [--clean]` | Render the site |
| `obsidian-page preview [--port 8000]` | Build and serve locally |
| `obsidian-page publish [--push] [--dry-run]` | Rebuild into the HTML branch |
| `obsidian-page new CATEGORY TITLE` | Create a post with frontmatter |
| `obsidian-page new-site PATH` | Scaffold a new vault |

## Publishing

`publish` creates a temporary worktree of the HTML branch, rebuilds the whole
site there, removes files listed in `.obsidian-page-manifest.json` that are no
longer generated, commits, and optionally pushes. It never switches branches
in your working tree and never prunes `README`, `src/`, or `.github/`.

Local publishing is available for emergencies, but the normal path is GitHub
Actions. The site workflow runs on pushes to the source branch:

```yaml
name: Publish

on:
  push:
    branches: [source]
  workflow_dispatch:

permissions:
  contents: write

jobs:
  publish:
    runs-on: ubuntu-latest
    steps:
      - uses: actions/checkout@v4
        with:
          ref: source
          fetch-depth: 0
      - uses: actions/setup-python@v5
        with:
          python-version: "3.12"
      - run: pip install "obsidian-page @ git+https://github.com/erichlf/obsidian-page.git"
      - run: |
          git config user.name "github-actions[bot]"
          git config user.email "41898282+github-actions[bot]@users.noreply.github.com"
          obsidian-page publish --push
```

The job always checks out `source`, so manual dispatch works even when the
selected branch is the HTML branch. The workflow file is kept on both branches
so it can be dispatched from the default branch.

## Migration from org-page

`tools/migrate.py` converts the existing org-syntax vault once. It reads old
`#+URI` values from the site repository's git history, converts bodies to
CommonMark, injects `permalink`, `category`, `updated`, `description`,
`keywords`, and `sort-key`, and repairs malformed YAML tag lines. Recipe
`updated` dates are the recipe's own date, which is when it was added to
`github.com/erichlf/recipes`; other pages use first-add dates. It is a
development tool and is not used at build time.

## Tests

```sh
uv run pytest
```

The tests include a golden path and tag-order check against the vendored
`tests/fixtures/reference` HTML. Those integration tests need the site checkout
at `~/workspace/erichlf.github.io` and skip when it is absent.

Screenshot comparison is development-only:

```sh
uv sync --dev
uv run playwright install chromium
uv run python tools/screenshots.py            # all pages
uv run python tools/screenshots.py --only /   # one page
```

The script hides the footer and the last-modification date, because those
intentionally differ from the old org-page output. The reference is the 2022
site, so pages edited in the vault since then still differ; use `--only` while
working on one page.
