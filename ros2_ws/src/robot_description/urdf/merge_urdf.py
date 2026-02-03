#!/usr/bin/env python3
"""
Merge waddle_description.urdf with inertial values from waddle_description_changed_axis.urdf
"""
import xml.etree.ElementTree as ET

# Parse both files
tree_base = ET.parse('waddle_description.urdf')
tree_changed = ET.parse('waddle_description_changed_axis.urdf')

root_base = tree_base.getroot()
root_changed = tree_changed.getroot()

# Create a mapping of link names to their inertial origin values from changed_axis file
inertial_map = {}
for link in root_changed.findall('.//link'):
    link_name = link.get('name')
    inertial = link.find('inertial')
    if inertial is not None:
        origin = inertial.find('origin')
        if origin is not None:
            inertial_map[link_name] = {
                'xyz': origin.get('xyz'),
                'rpy': origin.get('rpy')
            }

# Update the base file with inertial values from changed_axis
for link in root_base.findall('.//link'):
    link_name = link.get('name')
    if link_name in inertial_map:
        inertial = link.find('inertial')
        if inertial is not None:
            origin = inertial.find('origin')
            if origin is not None:
                origin.set('xyz', inertial_map[link_name]['xyz'])
                origin.set('rpy', inertial_map[link_name]['rpy'])
                print(f"Updated inertial origin for {link_name}")

# Save the merged URDF
tree_base.write('waddle_description_updated.urdf', encoding='utf-8', xml_declaration=True)
print("\nMerged URDF saved to waddle_description_updated.urdf")
