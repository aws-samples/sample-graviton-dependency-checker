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
Main application for Graviton Dependency Checker (GDC)
"""

import csv
import sys
from pathlib import Path
from typing import List

from .base import PackageResult
from .python import PythonPackageChecker
from .nodejs import NodeJSPackageChecker
from .java import JavaPackageChecker
from .dotnet import DotNetPackageChecker
from .golang import GoPackageChecker


class GDCApplication:
    """Main GDC application class."""
    
    def __init__(self):
        self.checkers = {
            'python': PythonPackageChecker(),
            'nodejs': NodeJSPackageChecker(),
            'java': JavaPackageChecker(),
            'dotnet': DotNetPackageChecker(),
            'golang': GoPackageChecker()
        }
    
    def detect_file_type(self, file_path: str) -> str:
        """Detect the file type based on filename and content."""
        if file_path.endswith('package.json'):
            return 'nodejs'
        elif file_path.endswith('pom.xml'):
            return 'java'
        elif file_path.endswith('build.gradle') or file_path.endswith('build.gradle.kts'):
            return 'java'
        elif file_path.endswith(('.csproj', '.fsproj', '.vbproj')):
            return 'dotnet'
        elif file_path.endswith(('go.mod', 'go.sum')):
            return 'golang'
        elif file_path.endswith(('requirements.txt', '.txt')):
            return 'python'
        else:
            # Try to detect based on content
            try:
                with open(file_path, 'r', encoding='utf-8') as f:
                    content = f.read().strip()
                    if content.startswith('module ') and 'require' in content:
                        return 'golang'
                    elif content.startswith('<Project') and 'PackageReference' in content:
                        return 'dotnet'
                    elif content.startswith('<?xml') and '<project' in content:
                        return 'java'
                    elif 'dependencies {' in content and ('implementation' in content or 'compile' in content):
                        return 'java'
                    elif content.startswith('{') and '"dependencies"' in content:
                        return 'nodejs'
                    else:
                        return 'python'
            except:
                return 'python'  # Default to python
    
    def process_file(self, input_file: str, output_file: str) -> None:
        """Process a dependency file and generate compatibility report."""
        # Detect file type
        file_type = self.detect_file_type(input_file)
        
        print(f"Graviton Dependency Checker (GDC) - ARM64 Compatibility Checker")
        print(f"Checking ARM64 compatibility for {file_type} packages in {input_file}")
        
        # Get appropriate checker
        checker = self.checkers[file_type]
        
        # Process dependencies
        try:
            results = checker.process_dependencies(input_file)
        except Exception as e:
            print(f"Error processing {input_file}: {e}")
            sys.exit(1)
        
        if not results:
            print(f"No packages found in {input_file}")
            sys.exit(1)
        
        # Save results to CSV
        self.save_results_to_csv(results, output_file)
        print(f"\nResults saved to {output_file}")
        
        # Print summary
        self.print_summary(results)
    
    def save_results_to_csv(self, results: List[PackageResult], output_file: str) -> None:
        """Save the compatibility check results to a CSV file."""
        fieldnames = [
            'name',
            'programming_language',
            'current_version',
            'status',
            'latest_version',
            'remarks'
        ]
        
        with open(output_file, 'w', newline='', encoding='utf-8') as csvfile:
            writer = csv.DictWriter(csvfile, fieldnames=fieldnames)
            writer.writeheader()
            
            for result in results:
                row = {
                    'name': result.name,
                    'programming_language': result.programming_language,
                    'current_version': result.current_version,
                    'status': result.status,
                    'latest_version': result.latest_version,
                    'remarks': result.remarks or ''
                }
                writer.writerow(row)
    
    def print_summary(self, results: List[PackageResult]) -> None:
        """Print a summary of the compatibility check results."""
        total = len(results)
        python_packages = [r for r in results if r.programming_language == 'python']
        nodejs_packages = [r for r in results if r.programming_language == 'nodejs']
        java_packages = [r for r in results if r.programming_language == 'java']
        dotnet_packages = [r for r in results if r.programming_language == 'dotnet']
        
        compatible = sum(1 for r in results if r.status.startswith('Compatible') and 'Incompatible' not in r.status)
        manual_verification = sum(1 for r in results if 'Manual Verification Required' in r.status)
        incompatible = sum(1 for r in results if 'Incompatible' in r.status)
        errors = sum(1 for r in results if r.status in ['Error', 'Network Error', 'Package Not Found'])
        
        print(f"\n=== Summary ===")
        if python_packages:
            print(f"Python packages: {len(python_packages)}")
        if nodejs_packages:
            print(f"Node.js packages: {len(nodejs_packages)}")
        if java_packages:
            print(f"Java packages: {len(java_packages)}")
        if dotnet_packages:
            print(f".NET packages: {len(dotnet_packages)}")
        print(f"Compatible: {compatible}")
        print(f"Manual verification required: {manual_verification}")
        print(f"Potentially incompatible: {incompatible}")
        print(f"Errors/Not found: {errors}")


def main():
    """Main function to run GDC - the ARM64 compatibility checker."""
    input_file = "requirements.txt"
    output_file = "gdc_report.csv"
    
    # Parse command line arguments
    if len(sys.argv) > 1:
        input_file = sys.argv[1]
    if len(sys.argv) > 2:
        output_file = sys.argv[2]
    
    # Create and run GDC application
    app = GDCApplication()
    app.process_file(input_file, output_file)


if __name__ == "__main__":
    main()