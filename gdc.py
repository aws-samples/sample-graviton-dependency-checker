#!/usr/bin/env python3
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
Graviton Dependency Checker (GDC) - ARM64 Package Compatibility Checker

Verify ARM64 compatibility of Python, Node.js, Java, and .NET dependencies.
Supports requirements.txt (Python), package.json (Node.js), pom.xml (Maven), 
build.gradle (Gradle), and .csproj (.NET).

This is the main entry point that uses the modular GDC package structure.
"""

import sys
import os

# Add the current directory to Python path to ensure gdc package can be imported
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

try:
    from gdc.main import main
except ImportError as e:
    print(f"Error importing GDC modules: {e}")
    print("Please ensure all GDC files are present in the gdc/ directory.")
    sys.exit(1)

if __name__ == "__main__":
    main()