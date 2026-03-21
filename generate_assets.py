import os
import re
import asyncio
import xml.etree.ElementTree as ET
from playwright.async_api import async_playwright

def get_color_map(svg_content):
    colors = re.findall(r'fill="([^"]+)"', svg_content)
    # Filter unique colors, ignoring 'white' and 'none' (case-insensitive)
    unique_colors = sorted(list({c for c in colors if c.lower() not in ('white', 'none')}))
    color_map = {color: i + 1 for i, color in enumerate(unique_colors)}
    return color_map

def make_ausmalen(svg_content):
    # Set fill to none for all elements that have a fill attribute
    return re.sub(r'fill="[^"]+"', 'fill="none"', svg_content)

def make_zahlen(svg_content, color_map):
    ET.register_namespace('', "http://www.w3.org/2000/svg")
    root = ET.fromstring(svg_content)

    for elem in root.iter():
        fill = elem.attrib.get('fill', '').lower()
        if fill and fill not in ('none', 'white'):
            color = elem.attrib['fill']
            number = color_map.get(color, "?")
            elem.set('fill', 'none')

            # Simple heuristic for center point
            cx, cy = None, None
            if elem.tag.endswith('path'):
                d = elem.get('d', '')
                # Handle both comma and space separators for coordinates
                coords = re.findall(r'(\d+(?:\.\d+)?)[,\s]+(\d+(?:\.\d+)?)', d)
                if coords:
                    cx = sum(float(c[0]) for c in coords) / len(coords)
                    cy = sum(float(c[1]) for c in coords) / len(coords)
            elif elem.tag.endswith(('ellipse', 'circle')):
                cx = float(elem.get('cx', 0))
                cy = float(elem.get('cy', 0))

            if cx is not None and cy is not None:
                text = ET.SubElement(root, '{http://www.w3.org/2000/svg}text')
                text.set('x', str(cx))
                text.set('y', str(cy))
                text.set('font-size', '8')
                text.set('text-anchor', 'middle')
                text.set('dominant-baseline', 'central')
                text.set('fill', 'black')
                text.text = str(number)

    return ET.tostring(root, encoding='unicode')

async def generate_assets_for_svg(browser, name, content, color_map):
    page = await browser.new_page()

    versions = [
        (content, 'farbig'),
        (make_ausmalen(content), 'ausmalen'),
        (make_zahlen(content, color_map), 'zahlen')
    ]

    for svg_data, folder in versions:
        await page.set_content(svg_data)

        # Generate PDF
        pdf_path = f'pdf/{folder}/{name}.pdf'
        os.makedirs(os.path.dirname(pdf_path), exist_ok=True)
        await page.pdf(path=pdf_path, format="A4", print_background=True)

        # Generate PNG
        png_path = f'png/{folder}/{name}.png'
        os.makedirs(os.path.dirname(png_path), exist_ok=True)

        # To get a high resolution PNG, we can set the viewport or scale the SVG
        # Here we scale the SVG via CSS for the screenshot
        await page.add_style_tag(content="svg { width: 1000px; height: 1000px; }")
        svg_element = await page.query_selector("svg")
        if svg_element:
            await svg_element.screenshot(path=png_path, omit_background=True)

    await page.close()

async def main():
    svg_dir = 'svg'
    if not os.path.exists(svg_dir):
        print(f"Directory {svg_dir} not found.")
        return

    async with async_playwright() as p:
        browser = await p.chromium.launch()

        tasks = []
        for filename in os.listdir(svg_dir):
            if filename.endswith('.svg'):
                name = filename[:-4]
                with open(os.path.join(svg_dir, filename), 'r') as f:
                    content = f.read()

                color_map = get_color_map(content)
                tasks.append(generate_assets_for_svg(browser, name, content, color_map))

        if tasks:
            await asyncio.gather(*tasks)
            print(f"Generated assets (PDF & PNG) for {len(tasks)} SVGs.")

        await browser.close()

if __name__ == "__main__":
    asyncio.run(main())
