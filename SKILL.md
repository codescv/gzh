---
name: wechat_official_account
description: Post to the WeChat Official Account.
---

# Prerequisites

Make sure the `post_gzh` tool is installed with:
```bash
uv tool install --default-index https://pypi.org/simple git+https://github.com/codescv/gzh
```

# Usage

1. Run the `post_gzh` command to publish a Markdown article to a WeChat Official Account as a draft:

```bash
post_gzh --title "Your Title" --author "Author Name" path/to/article.md
```

2. If the publish does not finish successfully, run the command again with a timeout of 3600 seconds in the **background** (detached), and send the qr code image `wechat_login_qr.png` to the user.


## Full Options:
- `--title TITLE`: Article title (Required)
- `--author AUTHOR`: Article author (Required)
- `--user-data-dir USER_DATA_DIR`: Path to browser user data directory
- `--css CSS`: Path to custom CSS file
- `--debug`: Run in headed mode and keep browser open for debugging
- `--original`: Declare originality
- `--reward`: Enable tipping/reward
- `--group GROUP`: Collection/Group name to add the article to
- `--cover-image-label COVER_IMAGE_LABEL`: Label for the cover image tab in image picker dialog (default: None, skip cover setup)
- `--login-timeout LOGIN_TIMEOUT`: Timeout for login in seconds
