import pandas as pd
import json
import re

def convert_string_float(final_price):
    if final_price:
        price_str = str(final_price).strip()
        price_str = price_str.replace('"', '').replace("'", '')
        try:
            price = float(price_str)
        except ValueError:
            price = 0.0
    else:
        price = 0.0
    return price

def extract_colors_and_style(text):
    colors = []
    style = None
    # Simple color and style keywords matching (examples)
    color_keywords = ['Navy', 'Pink', 'Red', 'Blue', 'Green', 'Black', 'White', 'Yellow', 'Orange', 'Purple', 'Gray', 'Brown']
    style_keywords = ['Casual', 'Formal', 'Sport', 'Elegant', 'Vintage', 'Bohemian', 'Classic', 'Modern', 'Street']

    for color in color_keywords:
        if re.search(r'\b' + re.escape(color) + r'\b', text, re.IGNORECASE):
            colors.append(color)

    for style_word in style_keywords:
        if re.search(r'\b' + re.escape(style_word) + r'\b', text, re.IGNORECASE):
            style = style_word
            break

    return colors, style

# Load CSV using pandas
df = pd.read_csv('/Users/malaya.mohapatra/POC/KiroeComChatbot/data/amazon-products.csv', dtype=str)  # Read all columns as string for safe processing

json_array = []

for idx, row in df.iterrows():
    prod_id = f'default_prod_{idx+1:03d}'
    name = row.get('title', '') or ''
    description = row.get('description', '') or ''
    image_url = row.get('image_url', '') or ''
    size = str(row.get('product_dimensions', '')) or ''
    manufacturer = row.get('manufacturer', '') or ''
    department = row.get('department', '') or ''
    final_price = row.get('final_price', '')

    # Clean and convert price safely
    price = 0.0
    price = convert_string_float(final_price)
    # Derive color and style from description or title
    colors, style = extract_colors_and_style(str(description) + ' ' + name)

    json_obj = {
        "id": prod_id,
        "name": name,
        "description": description,
        "image_url": image_url,
        "size": [s.strip() for s in size.split(',')] if size else [],
        "color": colors if colors else [],
        "style": style if style else "",
        "manufacturer": manufacturer,
        "department": department,
        "price": price
    }

    json_array.append(json_obj)

# Write output to JSON file
with open('/Users/malaya.mohapatra/POC/KiroeComChatbot/data/amazon-products.json', 'w', encoding='utf-8') as jsonfile:
    json.dump(json_array, jsonfile, indent=4)
