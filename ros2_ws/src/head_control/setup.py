from setuptools import find_packages, setup
import os
from glob import glob

package_name = 'head_control'

setup(
    name=package_name,
    version='0.1.0',
    packages=find_packages(exclude=['test']),
    data_files=[
        ('share/ament_index/resource_index/packages',
            ['resource/' + package_name]),
        ('share/' + package_name, ['package.xml']),
        (os.path.join('share', package_name, 'launch'),
            glob(os.path.join('launch', '*launch.[pxy][yma]*'))),
        (os.path.join('share', package_name, 'config'),
            glob(os.path.join('config', '*.yaml'))),
    ],
    install_requires=['setuptools'],
    zip_safe=True,
    maintainer='waddle',
    maintainer_email='nic.koenig37@gmail.com',
    description='Head servo control for Waddle robot eye‑contact tracking',
    license='TODO: License declaration',
    extras_require={
        'test': [
            'pytest',
        ],
    },
    entry_points={
        'console_scripts': [
            'servo_interface_node = head_control.servo_interface_node:main',
            'head_controller_node = head_control.head_controller_node:main',
        ],
    },
)
