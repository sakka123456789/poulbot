from setuptools import setup

package_name = 'camera_test'

setup(
    name=package_name,
    version='0.0.1',
    packages=[package_name],
    data_files=[
        ('share/ament_index/resource_index/packages',
            ['resource/' + package_name]),
        ('share/' + package_name, ['package.xml']),
    ],
    install_requires=['setuptools'],
    zip_safe=True,
    maintainer='votre_nom',
    maintainer_email='votre_email@example.com',
    description='Détection de lignes avec caméra pour robot',
    license='Apache License 2.0',
    tests_require=['pytest'],
    entry_points={
        'console_scripts': [
            'line_detection_publisher = camera_test.line_detection_publisher:main',
            'line_angles_subscriber = camera_test.line_angles_subscriber:main',
           
        ],
    },
)
