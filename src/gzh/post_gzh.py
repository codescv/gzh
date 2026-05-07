import asyncio
import os
from playwright.async_api import async_playwright, Page, BrowserContext, expect

import markdown
import argparse
import sys
import css_inline

DEFAULT_CSS = """
<style>
    body {
        font-family: -apple-system, BlinkMacSystemFont, "Segoe UI", Helvetica, Arial, sans-serif, "Apple Color Emoji", "Segoe UI Emoji";
        line-height: 1.6;
        color: #333;
        max-width: 800px;
        margin: 0 auto;
        padding: 2rem;
        background-color: #fff;
    }
    h1, h2, h3, h4, h5, h6 {
        margin-top: 24px;
        margin-bottom: 16px;
        font-weight: 600;
        line-height: 1.25;
    }
    h1 { font-size: 1.3em; color: #d57640; border-bottom: 1px solid #eaecef; padding-bottom: .3em; }
    h2 { font-size: 1.1em; border-left: 4px solid #07c160; padding-left: 10px; border-bottom: 1px solid #eaecef; padding-bottom: .3em; }
    h3 { font-size: 1.0em; }
    p { margin-top: 0; margin-bottom: 16px; font-size: 0.9em;}
    blockquote {
        margin: 0;
        padding: 0 1em;
        color: #6a737d;
        border-left: 0.25em solid #dfe2e5;
        font-size: 0.9em;
    }
    ul, ol {
        padding-left: 2em;
        margin-top: 0;
        margin-bottom: 16px;
        font-size: 0.9em;
    }
    code {
        padding: .2em .4em;
        margin: 0;
        font-size: 85%;
        background-color: rgba(27,31,35,.05);
        border-radius: 6px;
        font-family: SFMono-Regular,Consolas,Liberation Mono,Menlo,monospace;
    }
    pre {
        padding: 16px;
        overflow: auto;
        font-size: 85%;
        line-height: 1.45;
        background-color: #f6f8fa;
        border-radius: 6px;
    }
    pre code {
        background-color: transparent;
        padding: 0;
    }
    img {
        max-width: 100%;
        box-sizing: content-box;
        background-color: #fff;
    }
    a { color: #0366d6; text-decoration: none; }
    a:hover { text-decoration: underline; }
    hr {
        height: 0.25em;
        padding: 0;
        margin: 24px 0;
        background-color: #e1e4e8;
        border: 0;
    }
</style>
"""

async def publish_to_wechat(
  page: Page,
  context: BrowserContext,
  title: str,
  author: str,
  html_content: str,
  login_timeout: int,
  original: bool,
  reward: bool,
  group: str,
  cover_image_label: str,
):
    # 打开微信公众平台
    await page.goto("https://mp.weixin.qq.com/")
    await page.wait_for_timeout(3000)

    qr_screenshot_path = os.path.join(os.getcwd(), "wechat_login_qr.png")
    await page.screenshot(path=qr_screenshot_path)
    print(f"QR_READY")

    # 等待登录（如果未登录，这里会阻塞等待你扫码）
    # 我们通过等待“文章”按钮出现来判断是否成功进入了后台
    article_btn = page.get_by_text("文章", exact=True)
    print("正在等待加载或扫码登录...")
    try:
        await article_btn.wait_for(state="visible", timeout=login_timeout) # 给 login_timeout 毫秒时间扫码
    except Exception as e:
        print(f"登录超时或失败，已保存截图至: {qr_screenshot_path}")
        raise e

    # 登录成功后清理刚才生成的二维码截图文件
    if os.path.exists(qr_screenshot_path):
        try:
            os.remove(qr_screenshot_path)
        except OSError:
            pass
    print("登录成功，正在创建新图文...")

    # 点击“文章”会打开一个新标签页，我们需要捕获这个新页面
    async with context.expect_page() as new_page_info:
        await article_btn.click()
    
    new_page = await new_page_info.value
    await new_page.wait_for_load_state("domcontentloaded")

    # 填写标题和作者
    title_input = new_page.get_by_role("textbox", name="请在这里输入标题")
    await title_input.fill(title)

    author_input = new_page.get_by_role("textbox", name="请输入作者")
    await author_input.fill(author)

    # 插入富文本内容 (使用剪贴板注入法)

    # 在页面上下文中执行剪贴板写入
    js_clipboard_code = """
    async (html) => {
        try {
            const type = "text/html";
            const blob = new Blob([html], { type });
            const data = [new ClipboardItem({ [type]: blob })];
            await navigator.clipboard.write(data);
        } catch (e) {
            console.error('Clipboard API failed, using fallback', e);
            const div = document.createElement('div');
            div.contentEditable = true;
            div.innerHTML = html;
            document.body.appendChild(div);
            div.focus();
            document.execCommand('selectAll', false, null);
            document.execCommand('copy', false, null);
            document.body.removeChild(div);
        }
    }
    """
    await new_page.evaluate(js_clipboard_code, html_content)
    await new_page.wait_for_timeout(500)

    # 点击编辑器主体以获取焦点
    await new_page.locator("#js_editor").click()
    await new_page.wait_for_timeout(500)

    # 模拟键盘粘贴 (Mac 上使用 Meta+V, Windows 上应改为 Control+V)
    # 你的系统是 darwin (Mac)，所以使用 Meta+V
    await new_page.keyboard.press("Meta+V")
    
    # 稍微等待一下粘贴完成和内容渲染
    await new_page.wait_for_timeout(500)

    # 滚动到底部处理设置项
    print("正在滚动到页面底部以加载设置项...")
    # 微信编辑器的设置区域可能在特定的容器内滚动，或者在 body 滚动
    await new_page.evaluate("window.scrollTo(0, document.body.scrollHeight)")
    await new_page.wait_for_timeout(2000)

    # 封面设置: 点击从图片库选择 -> 标题图 -> 任选一张 -> 确定
    if cover_image_label:
        print(f"开始设置封面 (标签: {cover_image_label})...")
        # Hover over the cover area first to reveal if it's a hover menu
        cover_area = new_page.locator(".js_cover_btn_area").filter(visible=True).first
        if await cover_area.count() == 0:
            raise Exception("未找到封面区域 (.js_cover_btn_area)")
        await cover_area.hover()
        print("已悬停在封面区域")
        await new_page.wait_for_timeout(500)
        
        # 恢复 visible=True 过滤，并使用 wait_for 等待它变为可见
        cover_btn = new_page.locator(".js_imagedialog").filter(visible=True).first
        try:
            print("等待 '从图片库选择' 按钮变为可见...")
            await cover_btn.wait_for(state="visible", timeout=5000)
            await cover_btn.click()
        except Exception as e:
            screenshot_path = os.path.join(os.getcwd(), "wechat_cover_click_error.png")
            await new_page.screenshot(path=screenshot_path)
            print(f"点击封面按钮失败 (wait_for timeout or click failed)，截图已保存至: {screenshot_path}")
            raise e


        print("点击了 '从图片库选择'，等待弹窗加载...")
        await new_page.wait_for_timeout(2000)
        
        # 切换到对应的封面标签页
        tab = new_page.locator(".weui-desktop-menu__link").filter(has_text=cover_image_label).first
        if await tab.count() == 0:
            raise Exception(f"未找到 '{cover_image_label}' 页签")
        await tab.click()
        print(f"切换到 '{cover_image_label}' 页签，等待图片加载...")
        await new_page.wait_for_timeout(2000)
        
        # 选择第一张图片
        img = new_page.locator(".weui-desktop-img-picker__item").filter(visible=True).first
        if await img.count() == 0:
            raise Exception("未找到可用图片 (.weui-desktop-img-picker__item)")
        await img.click()
        print("选择了第一张图片")
        await new_page.wait_for_timeout(1000)
        
        # 点击第一步确定/下一步
        confirm_btn = new_page.locator(".weui-desktop-dialog__ft .weui-desktop-btn_primary").filter(visible=True).first
        if await confirm_btn.count() == 0:
            raise Exception("未找到底部确定按钮")
        await confirm_btn.click()
        print("点击了第一步确定/下一步按钮")
        await new_page.wait_for_timeout(5000)
        
        # 二次确认：微信选图后往往是一个“下一步”（比如裁剪页面），需要再点击一次“确定”
        final_confirm_btn = new_page.locator(".weui-desktop-dialog__ft .weui-desktop-btn_primary").filter(visible=True).first
        if await final_confirm_btn.count() > 0:
            print("发现第二步确认按钮，正在点击...")
            await final_confirm_btn.click()
            await new_page.wait_for_timeout(3000)
    else:
        print("未指定封面标签(--cover-image-label)，跳过封面设置操作。")

    
    # 辅助函数：等待所有弹窗关闭
    async def wait_for_dialogs_to_close():
        # 微信的弹窗通常有 .weui-desktop-dialog__wrp 类
        dialogs = new_page.locator(".weui-desktop-dialog__wrp, .simple_dialog_content").filter(visible=True)
        if await dialogs.count() > 0:
            print("等待现有弹窗关闭...")
            await new_page.keyboard.press("Escape")
            await new_page.wait_for_timeout(500)
            if await dialogs.count() > 0:
                # 尝试点击关闭按钮
                close_btn = new_page.locator(".weui-desktop-dialog__close-btn").filter(visible=True).first
                if await close_btn.count() > 0:
                    await close_btn.click()
                await new_page.wait_for_timeout(500)

    # 原创声明
    if original:
        print("正在设置原创声明...")
        await new_page.evaluate("window.scrollTo(0, document.body.scrollHeight)")
        
        original_btn = new_page.get_by_text("未声明").filter(visible=True).first
        if await original_btn.count() == 0:
            original_btn = new_page.locator(".setting-group__title").get_by_text("原创").filter(visible=True).first
        
        if await original_btn.count() > 0:
            print("打开原创设置弹窗...")
            await original_btn.scroll_into_view_if_needed()
            await original_btn.click(force=True)
            await new_page.wait_for_timeout(3000)
            
            try:
                ok_btn = new_page.get_by_role("button", name="确定").filter(visible=True).first
                if await ok_btn.count() > 0:
                    agree_checkbox = new_page.locator("label:has-text('我已阅读并同意')").filter(visible=True).first
                    if await agree_checkbox.count() > 0:
                        # 检查是否已经勾选，避免重复点击导致取消勾选
                        inner_input = agree_checkbox.locator("input")
                        is_checked = await inner_input.is_checked() if await inner_input.count() > 0 else False
                        
                        if not is_checked:
                            labeled_input = new_page.get_by_label("我已阅读并同意").filter(visible=True).first
                            if await labeled_input.count() > 0:
                                is_checked = await labeled_input.is_checked()
                        
                        if not is_checked:
                            await agree_checkbox.click()
                            await new_page.wait_for_timeout(500)
                    
                    await ok_btn.click()
                    print("原创声明操作已确认")
                    # 等待 UI 更新状态
                    await new_page.wait_for_timeout(500)
                else:
                    print("未找到确定按钮，可能已声明或弹窗未弹出")
                
                await wait_for_dialogs_to_close()
            except Exception as e:
                print(f"原创弹窗交互失败: {e}")
                await wait_for_dialogs_to_close()
        else:
            print("未找到原创设置入口")

    # 赞赏 (通常需要原创后才能操作)
    if reward:
        print("正在开启赞赏...")
        # 循环等待赞赏变为可用，因为原创确认后 UI 刷新有延迟
        for _ in range(5):
            reward_btn = new_page.locator(".js_reward_setting_title").filter(visible=True).first
            if await reward_btn.count() == 0:
                reward_btn = new_page.get_by_text("赞赏").filter(visible=True).first
            
            if await reward_btn.count() > 0:
                is_disabled = await reward_btn.evaluate("node => node.classList.contains('disabled')")
                if not is_disabled:
                    print("赞赏按钮已激活，准备点击...")
                    break
                else:
                    print("等待赞赏按钮激活...")
                    await new_page.wait_for_timeout(500)
            else:
                print("未找到赞赏按钮，重试...")
                await new_page.wait_for_timeout(500)
        
        if await reward_btn.count() > 0:
            is_disabled = await reward_btn.evaluate("node => node.classList.contains('disabled')")
            if is_disabled:
                print("赞赏按钮最终仍处于禁用状态")
            else:
                await reward_btn.scroll_into_view_if_needed()
                await reward_btn.click(force=True)
                await new_page.wait_for_timeout(500)
                
                try:
                    reward_ok = new_page.get_by_role("button", name="确定").filter(visible=True).first
                    if await reward_ok.count() > 0:
                        await reward_ok.click()
                        print("赞赏设置已确认")
                    else:
                        print("未找到赞赏确认按钮")
                    
                    await new_page.wait_for_timeout(500)
                    await wait_for_dialogs_to_close()
                except Exception as e:
                    print(f"赞赏设置失败: {e}")
                    await wait_for_dialogs_to_close()
        else:
            print("未找到赞赏设置入口")

    # 合集 (分组)
    if group:
        print(f"正在设置合集: {group}...")
        await new_page.evaluate("window.scrollTo(0, document.body.scrollHeight)")
        
        album_area = new_page.locator("#js_article_tags_area").filter(visible=True).first
        if await album_area.count() > 0:
            await album_area.scroll_into_view_if_needed()
            
            # 检查复选框是否已勾选
            checkbox = album_area.locator("input[type='checkbox']")
            is_checked = await checkbox.is_checked()
            if not is_checked:
                # 点击 label 往往比点击隐藏的 input 更稳
                await album_area.locator("label.frm_checkbox_label").click(force=True)
                await new_page.wait_for_timeout(500)
            
            # 点击“未添加”或编辑图标进入选择
            edit_btn = album_area.locator(".js_article_tags_label").filter(visible=True).first
            await edit_btn.click(force=True)
            await new_page.wait_for_timeout(500)
            
            try:
                search_input = new_page.get_by_placeholder("请选择合集").filter(visible=True).first
                if await search_input.count() > 0:
                    await search_input.fill(group)
                    await new_page.wait_for_timeout(500)
                    
                    # 尝试多种定位列表项的方式
                    target = new_page.get_by_text(group, exact=True).filter(visible=True).last
                    if await target.count() > 0:
                        await target.click()
                        print(f"已选中合集: {group}")
                    else:
                        print(f"列表中未找到合集: {group}，尝试回车")
                        await new_page.keyboard.press("Enter")
                    
                    await new_page.wait_for_timeout(500)
                
                # 点击确定
                ok_btn = new_page.get_by_role("button", name="确认").filter(visible=True).first
                if await ok_btn.count() > 0:
                    await ok_btn.click()
                else:
                    await new_page.keyboard.press("Escape")
            except Exception as e:
                print(f"合集设置失败: {e}")
        else:
            print("未找到合集设置入口")

    

    # 保存为草稿
    print("正在保存为草稿...")
    save_btn = new_page.get_by_role("button", name="保存为草稿").filter(visible=True).first
    await save_btn.click()

    # 验证是否保存成功
    await expect(new_page.locator("text=已保存 >> visible=true")).to_be_visible(timeout=30000)
    print("文章已成功保存为草稿！")


def fix_cuddled_lists(text: str) -> str:
    import re
    lines = text.split('\n')
    new_lines = []
    
    # Match bullet lists or numbered lists
    list_item_pattern = re.compile(r'^\s*([-+*]|\d+\.)\s')
    
    for i, line in enumerate(lines):
        if list_item_pattern.match(line):
            if i > 0:
                prev_line = lines[i-1]
                if prev_line.strip() and not list_item_pattern.match(prev_line):
                    # Previous line is not empty and not a list item
                    new_lines.append('')
        new_lines.append(line)
        
    return '\n'.join(new_lines)


def convert_md_to_html(md_file: str, css_file: str = None) -> str:
    with open(md_file, "r", encoding="utf-8") as f:
        text = f.read()
    
    # Preprocess to support lists without preceding blank lines
    text = fix_cuddled_lists(text)
    
    # Convert markdown to HTML
    html_body = markdown.markdown(text, extensions=['fenced_code', 'tables', 'sane_lists'])
    
    # Get CSS content
    css_content = DEFAULT_CSS
    if css_file:
        if os.path.exists(css_file):
            with open(css_file, "r", encoding="utf-8") as f:
                css_content = f"<style>\n{f.read()}\n</style>"
        else:
            print(f"Warning: CSS file '{css_file}' not found. Using default styles.")

    # Wrap in HTML structure
    full_html = f"""<!DOCTYPE html>
<html lang="en">
<head>
    <meta charset="UTF-8">
    <meta name="viewport" content="width=device-width, initial-scale=1.0">
    <title>Converted Article</title>
    {css_content}
</head>
<body>
{html_body}
</body>
</html>"""
    
    # Inline CSS
    try:
        inlined_html = css_inline.inline(full_html)
        return inlined_html
    except Exception as e:
        print(f"Warning: CSS inlining failed: {e}")
        return full_html


async def main():
    parser = argparse.ArgumentParser(description="Publish Markdown article to WeChat Official Account as draft.")
    parser.add_argument("input", help="Path to the input markdown file")
    parser.add_argument("--title", required=True, help="Article title")
    parser.add_argument("--author", required=True, help="Article author")
    default_user_data_dir = os.path.join(os.path.expanduser("~"), "Documents", "browser")
    parser.add_argument("--user-data-dir", default=default_user_data_dir, help="Path to browser user data directory")
    parser.add_argument("--css", help="Path to custom CSS file")
    parser.add_argument("--debug", action="store_true", help="Run in headed mode and keep browser open for debugging")
    
    parser.add_argument("--original", action="store_true", default=True, help="Declare originality")
    parser.add_argument("--reward", action="store_true", default=True, help="Enable tipping/reward")
    parser.add_argument("--group", help="Collection/Group name to add the article to")
    parser.add_argument("--cover-image-label", default=None, help="Label for the cover image tab in image picker dialog (default: None, skip cover setup)")
    parser.add_argument("--login-timeout", type=int, default=60, help="Timeout for login in seconds")
    
    args = parser.parse_args()

    if not os.path.exists(args.input):
        print(f"Error: Input file '{args.input}' not found.")
        sys.exit(1)

    print(f"Converting {args.input} to HTML...")
    try:
        html_content = convert_md_to_html(args.input, args.css)
        if args.debug:
            with open('/tmp/output.html', 'w') as f:
                f.write(html_content)
            print("HTML content saved to /tmp/output.html")
    except Exception as e:
        print(f"Conversion failed: {e}")
        sys.exit(1)

    # Directory to store browser data (cookies, local storage, etc.)
    user_data_dir = os.path.abspath(args.user_data_dir)
    headless_mode = not args.debug
    
    async with async_playwright() as p:
        print(f"Launching Chrome with user data at: {user_data_dir}")
        print(f"Headless mode: {headless_mode}")
        
        # launch_persistent_context creates a browser context that persists data to disk
        # channel="chrome" attempts to use the system installed Google Chrome
        context = await p.chromium.launch_persistent_context(
            user_data_dir,
            channel="chrome",
            headless=headless_mode,
            viewport=None,  # Use window size
            no_viewport=True if not headless_mode else False,
        )
        
        page = context.pages[0] if context.pages else await context.new_page()
        
        print("Browser opened. Press Ctrl+C to stop script and close browser.")
        try:
            await publish_to_wechat(
                page, context, args.title, args.author, html_content,
                original=args.original,
                reward=args.reward,
                group=args.group,
                cover_image_label=args.cover_image_label,
                login_timeout=args.login_timeout * 1000
            )
            
            if args.debug:
                print("Debug mode enabled. Browser will remain open. Press Ctrl+C to exit.")
                await asyncio.Future()
        finally:
            print("\nClosing browser...")
            try:
                await page.wait_for_timeout(10000)
                await context.close()
                print("Browser closed.")
            except Exception:
                pass


def entrypoint():
    asyncio.run(main())


if __name__ == '__main__':
    entrypoint()