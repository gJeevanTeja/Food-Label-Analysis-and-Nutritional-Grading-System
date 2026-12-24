import os
import time
import requests
import pandas as pd

def get_target_categories():
    return {
        "Biscuits & Cookies": ["biscuits", "cookies", "crackers", "sweet biscuits"],
        "Chips & Snacks": ["chips", "crisps", "salty snacks", "snacks", "potato chips"],
        "Soft Drinks": ["soft drinks", "sodas", "carbonated drinks"],
        "Juices & Fruit Drinks": ["fruit juices", "juices", "fruit drinks", "nectars", "orange juice", "apple juice"],
        "Dairy & Milk Products": ["milk", "dairy", "yogurts", "cheeses", "dairy products"],
        "Cereals & Breakfast Foods": ["breakfast cereals", "cereals", "corn flakes", "muesli", "granola"],
        "Chocolate & Confectionery": ["chocolates", "chocolate", "confectioneries", "candies", "sweets"],
        "Instant Foods / Noodles": ["instant foods", "instant noodles", "noodles", "soups", "ready-to-eat meals"],
        "Sauces & Condiments": ["sauces", "condiments", "ketchup", "mayonnaise", "dressings"],
        "Bread & Bakery Products": ["breads", "bakery products", "cakes", "pastries", "buns"]
    }

def map_category_local(categories_list, keywords):
    """Check if any of the target keywords appear in the product's categories."""
    if not categories_list:
        return False
    # Join and lowercase for easy checking
    cat_str = " ".join(categories_list).lower()
    for kw in keywords:
        if kw in cat_str:
            return True
    return False

def fetch_products(keyword, page=1):
    """Fetch products from Open Food Facts API matching the keyword."""
    url = "https://world.openfoodfacts.org/api/v2/search"
    params = {
        "categories_tags": keyword,
        "fields": "code,product_name,brands,categories,categories_tags,ingredients_text,allergens,additives_tags,nutriments,nutriscore_grade,nova_group,image_url,image_ingredients_url,image_nutrition_url",
        "page_size": 100,
        "page": page
    }
    headers = {"User-Agent": "FoodLabelAnalysisProject/1.0 (student project)"}
    
    for attempt in range(3):
        try:
            response = requests.get(url, params=params, headers=headers, timeout=15)
            response.raise_for_status()
            data = response.json()
            return data.get("products", [])
        except requests.exceptions.RequestException as e:
            print(f"    [!] API Error: {e}. Retrying in 5 seconds... (Attempt {attempt+1}/3)")
            time.sleep(5)
    return []

def main():
    print("Starting Open Food Facts API collection...\n")
    target_categories = get_target_categories()
    
    collected_products = []
    seen_barcodes = set()
    
    # Stats trackers
    stats = {
        "total_duplicates_removed": 0,
        "missing_ingredients": 0,
        "missing_nutrition": 0,
        "missing_images": 0
    }
    
    for project_cat, keywords in target_categories.items():
        print(f"Category: {project_cat}")
        cat_products = []
        
        # Loop through keywords for the category
        for kw in keywords:
            if len(cat_products) >= 50:
                break
                
            page = 1
            # Fetch up to 5 pages per keyword to find enough valid products
            while page <= 5 and len(cat_products) < 50:
                time.sleep(1) # Respect rate limits
                products = fetch_products(kw, page=page)
                
                if not products:
                    break # No more products for this keyword
                    
                for p in products:
                    if len(cat_products) >= 50:
                        break
                        
                    code = p.get('code')
                    name = p.get('product_name')
                    categories_list = p.get('categories_tags', [])
                    
                    if not categories_list and p.get('categories'):
                        categories_list = [c.strip() for c in p.get('categories').split(',')]
                        
                    if not code or not name:
                        continue
                        
                    if code in seen_barcodes:
                        stats["total_duplicates_removed"] += 1
                        continue
                        
                    # Local verification of category
                    if not map_category_local(categories_list, keywords):
                        continue
                        
                    nutriments = p.get('nutriments', {})
                    
                    # Track quality
                    if not p.get('ingredients_text'):
                        stats["missing_ingredients"] += 1
                    if not nutriments:
                        stats["missing_nutrition"] += 1
                    if not p.get('image_url'):
                        stats["missing_images"] += 1
                    
                    # Build final product dict
                    product = {
                        'barcode': code,
                        'product_name': name,
                        'brands': p.get('brands'),
                        'categories': p.get('categories'),
                        'ingredients_text': p.get('ingredients_text'),
                        'allergens': p.get('allergens'),
                        'additives_tags': ','.join(p.get('additives_tags', [])) if isinstance(p.get('additives_tags'), list) else p.get('additives_tags'),
                        'energy_100g': nutriments.get('energy-kcal_100g', nutriments.get('energy_100g')),
                        'fat_100g': nutriments.get('fat_100g'),
                        'saturated_fat_100g': nutriments.get('saturated-fat_100g'),
                        'carbohydrates_100g': nutriments.get('carbohydrates_100g'),
                        'sugars_100g': nutriments.get('sugars_100g'),
                        'fiber_100g': nutriments.get('fiber_100g'),
                        'proteins_100g': nutriments.get('proteins_100g'),
                        'salt_100g': nutriments.get('salt_100g'),
                        'sodium_100g': nutriments.get('sodium_100g'),
                        'nutriscore': p.get('nutriscore_grade'),
                        'nova_group': p.get('nova_group'),
                        'image_url': p.get('image_url'),
                        'ingredients_image_url': p.get('image_ingredients_url'),
                        'nutrition_image_url': p.get('image_nutrition_url'),
                        'project_category': project_cat
                    }
                    
                    seen_barcodes.add(code)
                    cat_products.append(product)
                
                page += 1
                
        collected_products.extend(cat_products)
        print(f"Collected: {len(cat_products)}/50\n")
        
        if len(cat_products) < 50:
            print(f"    [!] Warning: Only obtained {len(cat_products)} products for {project_cat}\n")
            
    df_out = pd.DataFrame(collected_products)
    
    # Save datasets
    out_dir = os.path.join("data", "raw", "nutritional_data")
    os.makedirs(out_dir, exist_ok=True)
    
    out_file = os.path.join(out_dir, "food_products_500.csv")
    df_out.to_csv(out_file, index=False)
    
    # Generate and save category summary
    category_counts = df_out['project_category'].value_counts().to_dict()
    summary_data = []
    for cat in target_categories.keys():
        summary_data.append({'project_category': cat, 'product_count': category_counts.get(cat, 0)})
    
    df_summary = pd.DataFrame(summary_data)
    summary_file = os.path.join(out_dir, "category_summary.csv")
    df_summary.to_csv(summary_file, index=False)
    
    # Verification checks
    total_collected = len(df_out)
    unique_barcodes = df_out['barcode'].nunique()
    
    print("Final:")
    print(f"Total products collected: {total_collected}")
    print("\nCounts for every category:")
    for cat in target_categories.keys():
        print(f"  - {cat}: {category_counts.get(cat, 0)}")
        
    print("\nData Quality:")
    print(f"Number of duplicate barcodes removed: {stats['total_duplicates_removed']}")
    print(f"Number of products missing ingredients: {stats['missing_ingredients']}")
    print(f"Number missing nutrition data: {stats['missing_nutrition']}")
    print(f"Number missing images: {stats['missing_images']}")
    
    print(f"\nFinal CSV path: {out_file}")
    
    if total_collected != 500:
        print(f"\n[!] VERIFICATION FAILED: Total rows == {total_collected} (Expected 500)")
    if unique_barcodes != total_collected:
        print(f"\n[!] VERIFICATION FAILED: Duplicates found in final dataset")

if __name__ == "__main__":
    main()
