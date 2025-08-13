import pandas as pd
import os
import csv

# --- 1. Hardcode the header information for the final output ---
HEADER_MAPPING = {
    'USA.YALESOMCI.INSTINV.ONEYRINDX.M': 'U.S. One-Year Confidence Index, Institutional',
    'USA.YALESOMCI.INSTINV.VALINDX.M': 'U.S. Valuation Confidence Index, Institutional',
    'USA.YALESOMCI.INSTINV.BUYDIPSINDX.M': 'U.S. Buy-on-Dips Confidence Index, Institutional',
    'USA.YALESOMCI.INSTINV.CRASHINDX.M': 'U.S. Crash Confidence Index, Institutional',
    'USA.YALESOMCI.INDVINV.ONEYRINDX.M': 'U.S. One-Year Confidence Index, Individual',
    'USA.YALESOMCI.INDVINV.VALINDX.M': 'U.S. Valuation Confidence Index, Individual',
    'USA.YALESOMCI.INDVINV.BUYDIPSINDX.M': 'U.S. Buy-on-Dips Confidence Index, Individual',
    'USA.YALESOMCI.INDVINV.CRASHINDX.M': 'U.S. Crash Confidence Index, Individual'
}


def process_source_file(filepath: str, inst_col_name: str, indv_col_name: str) -> pd.DataFrame:
    """
    Reads a source CSV line-by-line using Python's native CSV reader to
    build a DataFrame from scratch, bypassing pandas parsing errors.
    """
    with open(filepath, 'r', encoding='utf-8') as f:
        reader = csv.reader(f)
        all_rows = list(reader)

    if len(all_rows) < 3:
        print(f"Warning: File '{filepath}' is empty or invalid and will be skipped.")
        return pd.DataFrame()
        
    data_rows = all_rows[2:]
    # Handle rows that might have fewer than 5 columns
    data_rows_padded = [row + [None] * (5 - len(row)) for row in data_rows]
    df = pd.DataFrame(data_rows_padded, columns=['Date_col', 'Inst_val', 'Inst_err', 'Indv_val', 'Indv_err'])

    df = df[['Date_col', 'Inst_val', 'Indv_val']]
    df.columns = ['Date', inst_col_name, indv_col_name]
    
    df.replace(['-', '', 'NA', None], pd.NA, inplace=True)
    df.dropna(subset=['Date'], inplace=True)
    for col in [inst_col_name, indv_col_name]:
        df[col] = pd.to_numeric(df[col], errors='coerce')

    df['Date'] = pd.to_datetime(df['Date'], format='%m/%Y').dt.strftime('%Y-%m')
    df = df.set_index('Date')

    return df


def create_mapped_file():
    """
    Main function to dynamically find and unambiguously identify source files,
    merge them, apply a two-level header, and save the result.
    """
    keyword_to_series_map = {
        'confidence': {'inst': 'USA.YALESOMCI.INSTINV.ONEYRINDX.M', 'indv': 'USA.YALESOMCI.INDVINV.ONEYRINDX.M'},
        'valuation':  {'inst': 'USA.YALESOMCI.INSTINV.VALINDX.M', 'indv': 'USA.YALESOMCI.INDVINV.VALINDX.M'},
        'dips':       {'inst': 'USA.YALESOMCI.INSTINV.BUYDIPSINDX.M', 'indv': 'USA.YALESOMCI.INDVINV.BUYDIPSINDX.M'},
        'crash':      {'inst': 'USA.YALESOMCI.INSTINV.CRASHINDX.M', 'indv': 'USA.YALESOMCI.INDVINV.CRASHINDX.M'}
    }
    
    print("Scanning for source data files...")
    all_csv_files = []
    for dirpath, _, filenames in os.walk('.'):
        for filename in filenames:
            if filename.endswith('.csv') and 'icf_stock_market' in filename and 'mapped_data' not in filename:
                all_csv_files.append(os.path.join(dirpath, filename))

    if len(all_csv_files) < 4:
        print(f"\nError: Expected at least 4 source files, but found {len(all_csv_files)}.")
        return

    print(f"Found {len(all_csv_files)} potential source files.")
    
    # --- THE FINAL FIX: Unambiguous file identification logic ---
    file_map = {}
    
    # Create a copy to safely remove items from
    remaining_files = list(all_csv_files)
    
    # Find the most specific filenames first and remove them from the list
    for keyword in ['crash', 'dips', 'valuation']:
        found_path = next((path for path in remaining_files if f"_{keyword}_" in path), None)
        if found_path:
            file_map[keyword] = found_path
            remaining_files.remove(found_path)
            
    # The only file left should be the general 'confidence' file
    if remaining_files:
        # To be safe, confirm it is the confidence file
        confidence_path = next((path for path in remaining_files if '_confidence_' in path), None)
        if confidence_path:
            file_map['confidence'] = confidence_path

    # --- Process the correctly identified files ---
    processed_dfs = []
    print("\nProcessing correctly identified files...")
    
    for keyword, series_codes in keyword_to_series_map.items():
        filepath_to_process = file_map.get(keyword)
        
        if filepath_to_process:
            print(f"- Processing '{keyword}' data from: {os.path.basename(filepath_to_process)}")
            df = process_source_file(
                filepath_to_process, 
                inst_col_name=series_codes['inst'], 
                indv_col_name=series_codes['indv']
            )
            if not df.empty:
                processed_dfs.append(df)
        else:
            print(f"Warning: Could not find a matching source file for keyword '{keyword}'.")

    if len(processed_dfs) < 4:
        print("\nError: Failed to process all 4 data types. Aborting map creation.")
        return
        
    print("\nMerging all data sources...")
    merged_df = pd.concat(processed_dfs, axis=1)

    print("Applying two-level header...")
    target_column_order = list(HEADER_MAPPING.keys())
    merged_df = merged_df[target_column_order]

    multi_index_tuples = [(col, HEADER_MAPPING.get(col, '')) for col in merged_df.columns]
    merged_df.columns = pd.MultiIndex.from_tuples(multi_index_tuples)

    merged_df = merged_df.sort_index()
    merged_df.index.name = None
    
    output_filename = 'mapped_data.csv'
    merged_df.to_csv(output_filename, na_rep='NA', quoting=csv.QUOTE_NONNUMERIC)
    
    print(f"\nSUCCESS: Created the mapped file: '{output_filename}'")
    print(f"File includes the two-line header and {len(merged_df)} data rows.")

if __name__ == '__main__':
    create_mapped_file()