#!/usr/bin/env python3
"""
Copy joint axis values from waddle_description_changed_axis.urdf to waddle_description_updated.urdf
"""
import xml.etree.ElementTree as ET

# Parse both files
tree_base = ET.parse('waddle_description_updated.urdf')
tree_changed = ET.parse('waddle_description_changed_axis.urdf')

root_base = tree_base.getroot()
root_changed = tree_changed.getroot()

# Create a mapping of joint names to their axis values from changed_axis file
axis_map = {}
for joint in root_changed.findall('.//joint'):
    joint_name = joint.get('name')
    axis = joint.find('axis')
    if axis is not None:
        axis_map[joint_name] = axis.get('xyz')

# Update the base file with axis values from changed_axis
for joint in root_base.findall('.//joint'):
    joint_name = joint.get('name')
    if joint_name in axis_map:
        axis = joint.find('axis')
        if axis is not None:
            old_xyz = axis.get('xyz')
            new_xyz = axis_map[joint_name]
            if old_xyz != new_xyz:
                axis.set('xyz', new_xyz)
                print(f"Updated axis for {joint_name}: {old_xyz} -> {new_xyz}")

# Save the merged URDF
tree_base.write('waddle_description_updated.urdf', encoding='utf-8', xml_declaration=True)
print("\nUpdated URDF saved to waddle_description_updated.urdf")
