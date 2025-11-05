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
Python package compatibility checker for Graviton Dependency Checker (GDC)
"""

import re
import json
import requests
from typing import Dict, List, Tuple
from .base import BasePackageChecker, PackageResult


class PythonPackageChecker(BasePackageChecker):
    """Python package compatibility checker."""
    
    @property
    def programming_language(self) -> str:
        return 'python'
    
    def parse_dependencies(self, file_path: str) -> List[Tuple[str, str]]:
        """Parse requirements.txt and extract package names and versions."""
        packages = []
        
        try:
            with open(file_path, 'r', encoding='utf-8') as f:
                for line in f:
                    line = line.strip()
                    
                    # Skip empty lines and comments
                    if not line or line.startswith('#'):
                        continue
                    
                    # Skip git URLs and other non-PyPI sources
                    if line.startswith(('git+', 'http://', 'https://', '-e')):
                        continue
                    
                    # Extract package name and version
                    # Handle various formats: package==1.0.0, package>=1.0.0, package~=1.0.0, etc.
                    match = re.match(r'^([a-zA-Z0-9_-]+)([><=!~]+(.*))?', line)
                    if match:
                        package_name = match.group(1)
                        # Extract just the version number without the operator
                        if match.group(2):
                            # Remove the operator and get just the version
                            version_with_operator = match.group(2)
                            version_match = re.match(r'[><=!~]+(.+)', version_with_operator)
                            current_version = version_match.group(1).strip() if version_match else ""
                        else:
                            current_version = ""
                        packages.append((package_name, current_version))
        
        except FileNotFoundError:
            print(f"Error: {file_path} not found")
            raise
        
        return packages
    
    def check_package_compatibility(self, package_name: str, current_version: str = "") -> PackageResult:
        """Check if a package has arm64 wheels available on PyPI."""
        result = PackageResult(
            name=package_name,
            current_version=current_version,
            latest_version='Unknown',
            status='Unknown'
        )
        
        try:
            # Get package info from PyPI API
            url = f"https://pypi.org/pypi/{package_name}/json"
            
            response_data = self.network.make_request_with_backoff(url, max_retries=3, timeout=5)
            data = json.loads(response_data)
            
            result.latest_version = data['info']['version']
            
            # Determine which version to check
            target_version = self._determine_target_version(current_version, data, result.latest_version)
            
            # Check the target version for ARM64 compatibility
            target_files = data['releases'].get(target_version, [])
            
            # Analyze wheel compatibility
            wheel_analysis = self._analyze_wheel_compatibility(target_files)
            
            # Detect binary dependencies
            has_binary_deps = self._detect_binary_dependencies(data['info'], target_files)
            
            # Determine final status
            if wheel_analysis['has_arm64_wheels']:
                result.status = 'Compatible (ARM64 wheels available)'
            elif wheel_analysis['has_universal_wheels']:
                if has_binary_deps:
                    result.status = 'Manual Verification Required (Pure Python with optional binary deps - verify ARM64 support)'
                else:
                    result.status = 'Compatible (Pure Python)'
            elif wheel_analysis['has_source_only']:
                if has_binary_deps:
                    result.status = 'Potentially Incompatible (Source-only with binary dependencies)'
                else:
                    result.status = 'Manual Verification Required (Source distribution - verify compilation on ARM64)'
            else:
                result.status = 'Potentially Incompatible (No compatible distributions)'
        
        except requests.exceptions.HTTPError as e:
            if e.response.status_code == 404:
                result.status = 'Package Not Found'
                result.remarks = f"Package '{package_name}' not found on PyPI"
            else:
                result.status = 'Error'
                result.remarks = f"HTTP Error {e.response.status_code}: {e.response.reason}"
        
        except requests.exceptions.RequestException as e:
            result.status = 'Manual Verification Required'
            result.remarks = f"Network error prevented compatibility check: {str(e)}"
        
        except Exception as e:
            result.status = 'Manual Verification Required'
            result.remarks = f"Error prevented compatibility check: {str(e)}"
        
        return result
    
    def _determine_target_version(self, current_version: str, package_data: dict, latest_version: str) -> str:
        """Determine which version to check based on version specification."""
        if not current_version or current_version.strip() in ['', '*']:
            return latest_version
        
        # Handle specific versions (now clean without operators)
        if current_version.strip() in package_data['releases']:
            return current_version.strip()
        
        # If specified version not found, default to latest
        return latest_version
    
    def _parse_wheel_filename(self, filename: str) -> dict:
        """Parse wheel filename according to PEP 427 wheel naming convention."""
        if not filename.endswith('.whl'):
            return {}
        
        # Remove .whl extension
        basename = filename[:-4]
        
        # Split by '-' but handle cases where package name or version contains '-'
        parts = basename.split('-')
        
        if len(parts) < 5:
            return {}
        
        # Find the split point between version and build tag/python tag
        # Version should be the last part that looks like a version number
        version_idx = 1
        for i in range(1, len(parts)):
            part = parts[i]
            # Simple version detection - contains digits and dots/letters
            if re.match(r'^[0-9]+[0-9a-zA-Z._+-]*$', part):
                version_idx = i
            else:
                break
        
        if len(parts) < version_idx + 4:
            return {}
        
        name = '-'.join(parts[:version_idx])
        version = parts[version_idx]
        
        # Remaining parts: [build_tag], python_tag, abi_tag, platform_tag
        remaining = parts[version_idx + 1:]
        
        if len(remaining) == 3:
            # No build tag
            python_tag, abi_tag, platform_tag = remaining
            build_tag = None
        elif len(remaining) == 4:
            # Has build tag
            build_tag, python_tag, abi_tag, platform_tag = remaining
        else:
            return {}
        
        return {
            'name': name,
            'version': version,
            'build_tag': build_tag,
            'python_tag': python_tag,
            'abi_tag': abi_tag,
            'platform_tag': platform_tag
        }
    
    def _analyze_wheel_compatibility(self, files: list) -> dict:
        """Analyze wheel files for ARM64 compatibility."""
        analysis = {
            'has_arm64_wheels': False,
            'has_universal_wheels': False,
            'has_source_only': False,
            'wheel_details': []
        }
        
        has_wheels = False
        
        for file_info in files:
            filename = file_info.get('filename', '')
            
            if filename.endswith('.whl'):
                has_wheels = True
                wheel_info = self._parse_wheel_filename(filename)
                
                if wheel_info:
                    platform_tag = wheel_info.get('platform_tag', '')
                    abi_tag = wheel_info.get('abi_tag', '')
                    
                    # Check for ARM64 wheels
                    arm64_platforms = [
                        'macosx_11_0_arm64', 'macosx_12_0_arm64', 'macosx_13_0_arm64', 'macosx_14_0_arm64',
                        'linux_aarch64', 'win_arm64'
                    ]
                    
                    if any(arm_platform in platform_tag for arm_platform in arm64_platforms):
                        analysis['has_arm64_wheels'] = True
                    
                    # Check for universal wheels (pure Python)
                    if platform_tag == 'any' and abi_tag in ['none', 'abi3']:
                        analysis['has_universal_wheels'] = True
                    
                    analysis['wheel_details'].append({
                        'filename': filename,
                        'platform': platform_tag,
                        'abi': abi_tag,
                        'python': wheel_info.get('python_tag', '')
                    })
            
            elif filename.endswith(('.tar.gz', '.zip')):
                analysis['has_source_only'] = True
        
        # If no wheels at all, it's source-only
        if not has_wheels:
            analysis['has_source_only'] = True
        
        return analysis
    
    def _detect_binary_dependencies(self, package_info: dict, files: list) -> bool:
        """Detect if package has binary dependencies or native extensions."""
        
        # Check for C extension indicators in description/summary
        description = (package_info.get('description', '') + ' ' + 
                      package_info.get('summary', '')).lower()
        
        binary_keywords = [
            'c extension', 'cython', 'native', 'compiled', 'binary',
            'fortran', 'c++', 'cpp', 'cuda', 'opencl', 'blas', 'lapack'
        ]
        
        has_binary_keywords = any(keyword in description for keyword in binary_keywords)
        
        # Check if package has both source and binary distributions
        has_source = any(f.get('filename', '').endswith(('.tar.gz', '.zip')) for f in files)
        has_binary_wheels = any(f.get('filename', '').endswith('.whl') and 
                               not any(tag in f.get('filename', '') for tag in ['py2.py3-none-any', 'py3-none-any'])
                               for f in files)
        
        # Check package requirements for binary dependencies
        requires_dist = package_info.get('requires_dist', [])
        if requires_dist:
            binary_deps = ['numpy', 'scipy', 'pandas', 'pillow', 'opencv', 'tensorflow', 'torch']
            has_binary_deps = any(any(dep in req.lower() for dep in binary_deps) for req in requires_dist)
        else:
            has_binary_deps = False
        
        return has_binary_keywords or (has_source and has_binary_wheels) or has_binary_deps