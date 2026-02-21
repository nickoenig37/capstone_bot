import os
from glob import glob
from setuptools import find_packages, setup

package_name = 'conversation_workflow'

setup(
    name=package_name,
    version='0.0.0',
    packages=find_packages(exclude=['test']),
    data_files=[
        ('share/ament_index/resource_index/packages',
            ['resource/' + package_name]),
        ('share/' + package_name, ['package.xml']),

        # Manual import of the launch file
        (os.path.join('share', package_name, 'launch'), glob('launch/*.launch.py')),

        # Manual imports of non-py files
        ('share/' + package_name + '/components/wake_word', ['conversation_workflow/components/wake_word/waddle_wake_word.onnx']),
        ('share/' + package_name + '/assets/bootup_sounds', glob('conversation_workflow/assets/bootup_sounds/*.wav')),
    ],
    install_requires=['setuptools'],
    zip_safe=True,
    maintainer='waddle',
    maintainer_email='luai.hawa@gmail.com',
    description='TODO: Package description',
    license='TODO: License declaration',
    extras_require={
        'test': [
            'pytest',
        ],
    },
    entry_points={
        'console_scripts': [
            'conversation_manager_node = conversation_workflow.conversation_manager_node:main',
            'wake_word_node = conversation_workflow.wake_word_node:main',
            'stt_node = conversation_workflow.stt_node:main',
            'llm_node = conversation_workflow.llm_node:main',
            'tts_node = conversation_workflow.tts_node:main',
        ],
    },
)
