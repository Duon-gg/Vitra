"""Script to programmatically render the HTML Vitra banner and save as a high-quality PNG."""

from __future__ import annotations

from pathlib import Path

from playwright.sync_api import sync_playwright


def generate_banner():
    # Setup paths
    scripts_dir = Path(__file__).resolve().parent
    project_root = scripts_dir.parent
    html_file = project_root / "designs" / "github-banner" / "index.html"
    output_png = project_root / "assets" / "github-banner.png"

    # Ensure output directories exist
    project_root.joinpath("assets").mkdir(exist_ok=True)

    print(f"[*] Visualizing design from local HTML: {html_file}")
    print(f"[*] Target output path: {output_png}")

    if not html_file.exists():
        raise FileNotFoundError(f"Source banner HTML not found at: {html_file}")

    with sync_playwright() as p:
        print("[*] Launching headless Chromium browser...")
        browser = p.chromium.launch(headless=True)
        
        # Set exact 1280x640 viewport (Recommended GitHub Social Preview aspect ratio)
        context = browser.new_context(
            viewport={"width": 1280, "height": 640},
            device_scale_factor=2 # Super-sampling for retina/high-DPI crispness!
        )
        
        page = context.new_page()
        
        # Navigate to the HTML design file
        file_url = html_file.as_uri()
        page.goto(file_url)
        
        # Wait for web fonts (Plus Jakarta Sans, JetBrains Mono) and image resources to load fully
        print("[*] Waiting for assets and typography to render...")
        page.wait_for_timeout(2000)
        
        # Capture the full viewport screenshot
        print("[*] Taking high-resolution screenshot...")
        page.screenshot(path=str(output_png), type="png")
        
        print("[✓] Vitra GitHub banner successfully generated!")
        browser.close()


if __name__ == "__main__":
    try:
        generate_banner()
    except Exception as e:
        print(f"[!] Error generating banner: {e}")
        print("[*] Attempting to auto-install Playwright browsers if missing...")
        # Fallback command would run if needed, but we bubble it up to the shell command
        raise e
