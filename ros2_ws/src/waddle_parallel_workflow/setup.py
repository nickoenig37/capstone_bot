from glob import glob
import os

from setuptools import find_packages, setup

package_name = 'waddle_parallel_workflow'

setup(
    name=package_name,
    version='0.1.0',
    packages=find_packages(exclude=['test']),
    data_files=[
        ('share/ament_index/resource_index/packages',
            ['resource/' + package_name]),
        ('share/' + package_name, ['package.xml', 'README.md']),
        (os.path.join('share', package_name, 'launch'),
            glob(os.path.join('launch', '*launch.[pxy][yma]*'))),
    ],
    install_requires=['setuptools'],
    zip_safe=True,
    maintainer='waddle',
    maintainer_email='nic.koenig37@gmail.com',
    description='Parallel test workflow for body walking and head tracking',
    license='Apache-2.0',
    extras_require={
        'test': [
            'pytest',
        ],
    },
    entry_points={
        'console_scripts': [
            'body_walk_node = waddle_parallel_workflow.body_walk_node:main',
            'servo_hub_node = waddle_parallel_workflow.servo_hub_node:main',
        ],
    },
)