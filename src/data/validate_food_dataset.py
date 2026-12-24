import os
import pandas as pd

def validate_dataset():
    data_dir = os.path.join("data", "raw", "nutritional_data")
    dataset_path = os.path.join(data_dir, "food_products_500.csv")
    summary_path = os.path.join(data_dir, "category_summary.csv")
    
    if not os.path.exists(dataset_path):
        print(f"Error: {dataset_path} not found.")
        return
        
    df = pd.read_csv(dataset_path)
    
    print("--- VALIDATION RESULTS ---")
    
    # 1. Total rows = 500
    total_rows = len(df)
    print(f"1. Total rows = {total_rows} (Expected: 500) -> {'PASS' if total_rows == 500 else 'FAIL'}")
    
    # 2. Each project_category = exactly 50
    category_counts = df['project_category'].value_counts()
    all_50 = all(count == 50 for count in category_counts)
    print(f"2. Each project_category = exactly 50 -> {'PASS' if all_50 else 'FAIL'}")
    
    # 3. No duplicate barcodes
    num_duplicates = df['barcode'].duplicated().sum()
    print(f"3. No duplicate barcodes -> {'PASS' if num_duplicates == 0 else 'FAIL'} (Found: {num_duplicates})")
    
    # 4. Required columns exist
    required_cols = [
        'barcode', 'product_name', 'brands', 'categories', 'ingredients_text',
        'allergens', 'additives_tags', 'energy_100g', 'fat_100g', 'saturated_fat_100g',
        'carbohydrates_100g', 'sugars_100g', 'fiber_100g', 'proteins_100g',
        'salt_100g', 'sodium_100g', 'nutriscore', 'nova_group', 'image_url',
        'ingredients_image_url', 'nutrition_image_url', 'project_category'
    ]
    missing_cols = [col for col in required_cols if col not in df.columns]
    print(f"4. Required columns exist -> {'PASS' if not missing_cols else 'FAIL'} (Missing: {missing_cols})")
    
    # 5. Percentage of missing values for each column
    print("\n5. Percentage of missing values for each column:")
    missing_pct = (df.isnull().sum() / total_rows) * 100
    for col, pct in missing_pct.items():
        print(f"   {col}: {pct:.2f}%")
        
    # 6. Show first 10 rows
    print("\n6. First 10 rows (Product Names & Categories):")
    print(df[['barcode', 'product_name', 'project_category']].head(10).to_string(index=False))
    
    # 7. Show category counts
    print("\n7. Category counts:")
    print(category_counts.to_string())
    
    # 8. Show total number of unique products
    num_unique = df['barcode'].nunique()
    print(f"\n8. Total unique products: {num_unique}")

if __name__ == "__main__":
    validate_dataset()
