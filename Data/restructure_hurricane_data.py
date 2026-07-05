import pandas as pd

# Read the raw CSV
raw_data = []
with open('Data/Hurricane Data.csv', 'r') as f:
    lines = f.readlines()

current_hurricane_id = None
current_hurricane_name = None
current_record_count = 0
records_processed = 0

for line in lines:
    line = line.strip()
    if not line:
        continue
    
    parts = line.split(',')
    
    # Check if this is a header row (has Hurricane ID like AL012004)
    if parts[0].startswith('AL') and len(parts[0]) == 8 and parts[0][2:8].isdigit():
        # This is a header row
        current_hurricane_id = parts[0]
        current_hurricane_name = parts[1]
        current_record_count = int(parts[2])
        records_processed = 0
    else:
        # This is a data row - add the current hurricane info to it
        # Skip rows that are completely empty (all commas, no data)
        if current_hurricane_id is not None and any(parts):
            # Insert hurricane ID and name at the beginning
            new_row = [current_hurricane_id, current_hurricane_name] + parts
            raw_data.append(new_row)
            records_processed += 1

# Create DataFrame with proper column names
headers = ['HurricaneID', 'HurricaneName', 'Date', 'HoursUTC', 'Identifier', 'Status', 
           'Latitude', 'Longitude', 'MaxWindKts', 'MinPressure', 
           'R34_NE', 'R34_SE', 'R34_SW', 'R34_NW', 
           'R50_NE', 'R50_SE', 'R50_SW', 'R50_NW', 
           'R64_NE', 'R64_SE', 'R64_SW', 'R64_NW', 'MaxWindRadius']

df = pd.DataFrame(raw_data, columns=headers)

# ── Parse lat/lon into plain numbers ─────────────────────────────────────────
# HURDAT stores coordinates as strings like "30.3N" and "78.3W".
# We convert them once here so every downstream script reads ready-to-use floats.
# West longitudes become negative; South latitudes become negative.

def parse_lat(s):
    s = str(s).strip()
    return float(s[:-1]) if s[-1] == 'N' else -float(s[:-1])

def parse_lon(s):
    s = str(s).strip()
    return -float(s[:-1]) if s[-1] == 'W' else float(s[:-1])

df['LatFloat'] = df['Latitude'].apply(parse_lat)
df['LonFloat'] = df['Longitude'].apply(parse_lon)

# ── Convert max wind speed to mph ─────────────────────────────────────────────
# HURDAT records MaxWindKts in knots. The Saffir-Simpson scale is officially
# defined in mph, so we add WindMPH for use in category classification.
# 1 knot = 1.15078 mph.
# Note: R34/R50/R64 columns are RADII in nautical miles (distances, not speeds).
# Their column names refer to the knot threshold they measure out to, not the
# unit of the values themselves — so those columns stay in nautical miles.

df['MaxWindKts'] = pd.to_numeric(df['MaxWindKts'], errors='coerce')
df['WindMPH']    = (df['MaxWindKts'] * 1.15078).round(1)

# Save to new CSV
df.to_csv('Data/Hurricane Data Restructured.csv', index=False)
print(f"✓ Successfully restructured data!")
print(f"✓ Total records: {len(df)}")
print(f"✓ Unique hurricanes: {df['HurricaneID'].nunique()}")
print(f"\nFirst few rows:")
print(df.head(10))
print(f"\nSaved to: Data/Hurricane Data Restructured.csv")
