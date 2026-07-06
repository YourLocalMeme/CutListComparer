import streamlit as st
import re
import pandas as pd
from collections import Counter

# Set up the page layout
st.set_page_config(page_title="Production Cut List Comparer", layout="wide")
st.title("✂️ Production Cut List Comparison Tool")
st.write("Upload two text files to verify if their line items match 1-to-1, ignoring order and timestamps.")

# Updated regex to match dates (e.g., 7/1/2026) followed by times (e.g., 10:27:00 PM),
# while still allowing time-only formats.
TIME_REGEX = re.compile(
    r'^(\d{1,2}[/\-]\d{1,2}[/\-]\d{2,4}\s+)?\d{1,2}:\d{2}(:\d{2})?(\s?[AP]M)?$',
    re.IGNORECASE
)

# --- Configuration Section ---
# Define the 0-based column indices you want to ignore during comparison.
# 1 is the Time column, 2 is the Line Number column.
COLUMNS_TO_IGNORE = [1, 2, 9]

# 0-based column index you want to round (e.g., 7 for the 8th column).
# Set to None to disable rounding.
ROUND_COLUMN_0_BASED = 7
ROUND_DECIMALS = 2

def split_line(line):
    """
    Splits a line by tabs or multiple spaces. This prevents splitting single spaces
    inside descriptions like "Clear Anodized".
    """
    if '\t' in line:
        return line.split('\t')
    else:
        # Fallback for double spaces or tabs
        return re.split(r'\t| {2,}', line)


def round_value(val_str, decimals=2):
    """
    Attempts to round a string representation of a float to a specified number of decimals.
    Preserves trailing inches (") marks if present, and falls back to the original string
    if the column value is non-numeric text.
    """
    val_str = val_str.strip()
    # Check if the value has a double-quote (representing inches)
    has_quote = val_str.endswith('"')
    clean_str = val_str.rstrip('"').strip()

    try:
        val_float = float(clean_str)
        rounded_val = round(val_float, decimals)
        # Format to fixed decimal places (e.g., 112.5 -> '112.50')
        formatted_val = f"{rounded_val:.{decimals}f}"
        if has_quote:
            formatted_val += '"'
        return formatted_val
    except ValueError:
        # If the value is text (e.g., "SO/SX" or "DC0155-01A"), leave it untouched
        return val_str

def parse_file(file_content):
    """
    Separates the header paragraph from the tabular line items,
    and removes the specific columns listed in COLUMNS_TO_IGNORE.
    """
    headers = []
    line_items = []

    for line in file_content:
        line = line.strip()
        if not line:
            continue

        parts = split_line(line)

        # Step 1: Detect if this is a cut-list line item by checking for a timestamp
        is_line_item = False
        for part in parts:
            if TIME_REGEX.match(part.strip()):
                is_line_item = True
                break

        # Step 2: Process the line accordingly
        if is_line_item:
            # Apply rounding to the target column (using direct 0-based indexing)
            if ROUND_COLUMN_0_BASED is not None:
                target_idx = ROUND_COLUMN_0_BASED
                if target_idx < len(parts):
                    parts[target_idx] = round_value(parts[target_idx], ROUND_DECIMALS)

            # Rebuild the list, keeping only columns that are NOT in COLUMNS_TO_IGNORE
            cleaned_parts = [
                parts[idx].strip()
                for idx in range(len(parts))
                if idx not in COLUMNS_TO_IGNORE
            ]
            line_items.append(tuple(cleaned_parts))
        else:
            # It's a header paragraph line
            headers.append(line)

    return headers, line_items


def build_display_df(counter_data):
    """
    Converts unmatched items into a clean pandas DataFrame for display,
    safely handling rows with different column counts.
    """
    rows = []
    for item_tuple, count in counter_data.items():
        # Prepend the count to the rest of the fields
        rows.append((count,) + item_tuple)

    if not rows:
        return None

    # 1. Find the maximum row length in the list
    max_len = max(len(row) for row in rows)

    # 2. Pad any shorter rows with empty strings so they all have the same length
    padded_rows = []
    for row in rows:
        if len(row) < max_len:
            # Pad the difference
            padded_row = row + ("",) * (max_len - len(row))
        else:
            padded_row = row
        padded_rows.append(padded_row)

    # 3. Generate column names based on the maximum length
    num_cols = max_len - 1
    col_names = ["Unmatched Count"] + [f"Field {i+1}" for i in range(num_cols)]

    return pd.DataFrame(padded_rows, columns=col_names)


# --- File Upload Section ---
col1, col2 = st.columns(2)

with col1:
    file1 = st.file_uploader("Upload File A", type=["txt"])

with col2:
    file2 = st.file_uploader("Upload File B", type=["txt"])

if file1 and file2:
    # Read files
    file1_content = file1.read().decode("utf-8").splitlines()
    file2_content = file2.read().decode("utf-8").splitlines()

    # Parse files
    headers_a, items_a = parse_file(file1_content)
    headers_b, items_b = parse_file(file2_content)

    # --- Header Comparison Section ---
    st.divider()
    st.subheader("📝 Header Information")
    h_col1, h_col2 = st.columns(2)
    with h_col1:
        st.text_area(
            label=f"Header: {file1.name}",
            value="\n".join(headers_a),
            height=120,
            disabled=True,
            key="header_area_a"  # Unique key for File A
        )
    with h_col2:
        st.text_area(
            label=f"Header: {file2.name}",
            value="\n".join(headers_b),
            height=120,
            disabled=True,
            key="header_area_b"  # Unique key for File B
        )

    # --- Line Item Comparison Section ---
    st.subheader("📊 Cut List Line Items Comparison")

    # Track the count of each item (tuples are hashable, so Counter works perfectly)
    counter_a = Counter(items_a)
    counter_b = Counter(items_b)

    # Find the discrepancies
    extra_in_a = counter_a - counter_b  # Items in A but missing or fewer in B
    extra_in_b = counter_b - counter_a  # Items in B but missing or fewer in A

    # Check if they are a perfect 1-to-1 match
    if not extra_in_a and not extra_in_b:
        st.success(
            f"🎉 Success! The line items in both files are a perfect 1-to-1 match (ignored order and timestamps).")
        st.metric(label="Total Matched Line Items", value=len(items_a))
    else:
        st.error("❌ Discrepancy found! The line items do not match 1-to-1.")

        # Display the differences
        diff_col1, diff_col2 = st.columns(2)

        with diff_col1:
            st.markdown(f"**Items in {file1.name} that are missing or extra:**")
            df_extra_a = build_display_df(extra_in_a)
            if df_extra_a is not None:
                st.dataframe(df_extra_a, use_container_width=True)
            else:
                st.write("No extra items.")

        with diff_col2:
            st.markdown(f"**Items in {file2.name} that are missing or extra:**")
            df_extra_b = build_display_df(extra_in_b)
            if df_extra_b is not None:
                st.dataframe(df_extra_b, use_container_width=True)
            else:
                st.write("No extra items.")