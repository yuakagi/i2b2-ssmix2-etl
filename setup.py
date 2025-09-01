"""setup.py"""

from setuptools import setup, find_packages


def _get_requirements(file: str):
    """Load required libraries from requirements.txt"""
    return open(file, encoding="utf-8").read().splitlines()


setup(
    name="i2b2_ssmix_etl",
    version="0.0.0",
    description="ETL package for loading data into i2b2 using SS-MIX2.",
    author="Yu Akagi, MD",
    packages=find_packages(),
    python_requires=">=3.10",
    install_requires=_get_requirements("requirements.txt"),
    license="MIT",
)
