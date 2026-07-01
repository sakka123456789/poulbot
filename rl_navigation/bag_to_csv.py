import sqlite3
import os
import struct

bag_path = os.path.expanduser(
    "~/ros2_ws/rosbag2_2026_02_03-12_03_45/rosbag2_2026_02_03-12_03_45_0.db3"
)

conn = sqlite3.connect(bag_path)
cursor = conn.cursor()

cursor.execute("""
    SELECT m.timestamp, m.data
    FROM messages m
    WHERE m.topic_id = 25
    ORDER BY m.timestamp
""")

rows = cursor.fetchall()
conn.close()

print(f"{'time_sec':<20} {'front':<12} {'left':<12} {'right':<12} {'back':<12}")
print(f"{'':20} {'offset4':<12} {'offset8':<12} {'offset12':<12} {'offset16':<12}")
print("-" * 70)

for timestamp, data in rows:
    t     = round(timestamp / 1e9, 3)
    front = round(struct.unpack_from('f', data, 4)[0], 4)
    left  = round(struct.unpack_from('f', data, 8)[0], 4)
    right = round(struct.unpack_from('f', data, 12)[0], 4)
    back  = round(struct.unpack_from('f', data, 16)[0], 4)
    print(f"{t:<20} {front:<12} {left:<12} {right:<12} {back:<12}")
