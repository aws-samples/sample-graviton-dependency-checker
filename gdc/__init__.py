"""
Copyright Amazon.com, Inc. or its affiliates. All Rights Reserved.
SPDX-License-Identifier: MIT-0

Permission is hereby granted, free of charge, to any person obtaining a copy of this
software and associated documentation files (the "Software"), to deal in the Software
without restriction, including without limitation the rights to use, copy, modify,
merge, publish, distribute, sublicense, and/or sell copies of the Software, and to
permit persons to whom the Software is furnished to do so.

THE SOFTWARE IS PROVIDED "AS IS", WITHOUT WARRANTY OF ANY KIND, EXPRESS OR IMPLIED,
INCLUDING BUT NOT LIMITED TO THE WARRANTIES OF MERCHANTABILITY, FITNESS FOR A
PARTICULAR PURPOSE AND NONINFRINGEMENT. IN NO EVENT SHALL THE AUTHORS OR COPYRIGHT
HOLDERS BE LIABLE FOR ANY CLAIM, DAMAGES OR OTHER LIABILITY, WHETHER IN AN ACTION
OF CONTRACT, TORT OR OTHERWISE, ARISING FROM, OUT OF OR IN CONNECTION WITH THE
SOFTWARE OR THE USE OR OTHER DEALINGS IN THE SOFTWARE.
"""

"""
Graviton Dependency Checker (GDC) Package

A modular ARM64 compatibility checker for Python, Node.js, Java, and .NET dependencies.
"""

from .main import main, GDCApplication
from .base import BasePackageChecker, PackageResult, NetworkUtils
from .python import PythonPackageChecker
from .nodejs import NodeJSPackageChecker
from .java import JavaPackageChecker
from .dotnet import DotNetPackageChecker
from .golang import GoPackageChecker

__version__ = "1.0.0"
__author__ = "GDC Team"

__all__ = [
    'main',
    'GDCApplication',
    'BasePackageChecker',
    'PackageResult',
    'NetworkUtils',
    'PythonPackageChecker',
    'NodeJSPackageChecker',
    'JavaPackageChecker',
    'DotNetPackageChecker',
    'GoPackageChecker'
]