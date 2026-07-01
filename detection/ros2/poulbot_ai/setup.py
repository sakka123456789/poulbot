from setuptools import setup

package_name = "poulbot_ai"

setup(
    name=package_name,
    version="1.0.0",
    packages=[package_name],
    data_files=[
        ("share/ament_index/resource_index/packages",
            ["resource/" + package_name]),
        ("share/" + package_name, ["package.xml"]),
    ],
    install_requires=["setuptools"],
    zip_safe=True,
    maintainer="msi",
    maintainer_email="msi@example.com",
    description="YOLO AI node for poultry disease detection",
    license="MIT",
    tests_require=["pytest"],
    entry_points={
        "console_scripts": [
            "yolo_node = poulbot_ai.yolo_node:main",
        ],
    },
)
