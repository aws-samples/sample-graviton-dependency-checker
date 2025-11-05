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
Node.js package compatibility checker for Graviton Dependency Checker (GDC)
"""

import json
import re
import requests
from typing import Dict, List, Tuple
from .base import BasePackageChecker, PackageResult


class NodeJSPackageChecker(BasePackageChecker):
    """Node.js package compatibility checker."""
    
    @property
    def programming_language(self) -> str:
        return 'nodejs'
    
    def parse_dependencies(self, file_path: str) -> List[Tuple[str, str]]:
        """Parse package.json and extract dependency names and versions."""
        packages = []
        
        try:
            with open(file_path, 'r', encoding='utf-8') as f:
                data = json.load(f)
            
            # Extract dependencies and devDependencies
            dependencies = data.get('dependencies', {})
            dev_dependencies = data.get('devDependencies', {})
            
            # Combine all dependencies
            all_deps = {**dependencies, **dev_dependencies}
            
            for package_name, version_spec in all_deps.items():
                # Skip local file dependencies and git URLs
                if (version_spec.startswith(('file:', 'git+', 'http://', 'https://')) or
                    '/' in version_spec or package_name.startswith('_comment')):
                    continue
                
                packages.append((package_name, version_spec))
        
        except FileNotFoundError:
            print(f"Error: {file_path} not found")
            raise
        except json.JSONDecodeError as e:
            print(f"Error: Invalid JSON in {file_path}: {e}")
            raise
        
        return packages
    
    def check_package_compatibility(self, package_name: str, current_version: str = "") -> PackageResult:
        """Check if a Node.js package has arm64 support on npm."""
        result = PackageResult(
            name=package_name,
            current_version=current_version,
            latest_version='Unknown',
            status='Unknown'
        )
        
        try:
            # Get package info from npm registry API
            url = f"https://registry.npmjs.org/{package_name}"
            
            response_data = self.network.make_request_with_backoff(url, max_retries=3, timeout=5)
            data = json.loads(response_data)
            
            result.latest_version = data['dist-tags']['latest']
            
            # Check for native modules and platform-specific builds
            has_native_code = False
            
            # Check latest version for native code indicators
            latest_version_data = data['versions'].get(result.latest_version, {})
            
            # Check if package has native dependencies or platform-specific code
            has_gyp = 'gypfile' in latest_version_data or 'binding.gyp' in str(latest_version_data)
            has_native = 'cpu' in latest_version_data.get('dist', {}) or 'os' in latest_version_data.get('dist', {})
            
            # Check package.json for native indicators
            scripts = latest_version_data.get('scripts', {})
            has_build_script = any(key in scripts for key in ['install', 'preinstall', 'postinstall'])
            
            # Check for native module indicators
            dependencies = latest_version_data.get('dependencies', {})
            has_native_deps = any(dep in dependencies for dep in ['node-gyp', 'prebuild', 'prebuild-install'])
            
            if has_gyp or has_native or has_build_script or has_native_deps:
                has_native_code = True
            
            # Most npm packages work on ARM64
            
            if has_native_code:
                # Check if there are any explicit platform restrictions
                cpu_restrictions = latest_version_data.get('cpu', [])
                os_restrictions = latest_version_data.get('os', [])
                
                if cpu_restrictions and 'arm64' not in cpu_restrictions and 'arm' not in cpu_restrictions:
                    result.status = 'Potentially Incompatible (CPU restrictions)'
                elif os_restrictions and 'darwin' not in os_restrictions and 'linux' not in os_restrictions:
                    result.status = 'Potentially Incompatible (OS restrictions)'
                else:
                    # Check for prebuilt ARM64 binaries
                    has_prebuilt_arm64 = self._check_prebuilt_binaries(latest_version_data, package_name)
                    
                    if has_prebuilt_arm64:
                        result.status = 'Compatible (Prebuilt ARM64 binaries available)'
                    else:
                        result.status = 'Manual Verification Required (Native code - verify ARM64 compilation)'
            else:
                result.status = 'Compatible (Pure JavaScript)'
        
        except requests.exceptions.HTTPError as e:
            if e.response.status_code == 404:
                result.status = 'Package Not Found'
                result.remarks = f"Package '{package_name}' not found on npm"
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
    
    def _check_prebuilt_binaries(self, version_data: dict, package_name: str) -> bool:
        """Check if prebuilt ARM64 binaries are available for a native Node.js package."""
        
        # Check for node-pre-gyp configuration
        binary_config = version_data.get('binary', {})
        if binary_config:
            # Analyze node-pre-gyp path template
            remote_path = binary_config.get('remote_path', '')
            module_path = binary_config.get('module_path', '')
            
            # Common ARM64 indicators in binary paths
            arm64_indicators = ['arm64', 'aarch64', '{target_arch}', '{arch}']
            if any(indicator in remote_path or indicator in module_path for indicator in arm64_indicators):
                # Try to check if ARM64 binary actually exists
                return self._check_binary_availability(binary_config, package_name, version_data.get('version', ''))
        
        # Check package dependencies for prebuild tools
        dependencies = version_data.get('dependencies', {})
        dev_dependencies = version_data.get('devDependencies', {})
        all_deps = {**dependencies, **dev_dependencies}
        
        # If package uses prebuild-install, it likely has prebuilt binaries
        if 'prebuild-install' in all_deps or 'node-pre-gyp' in all_deps:
            return self._check_github_releases_for_arm64(package_name)
        
        return False
    
    def _check_binary_availability(self, binary_config: dict, package_name: str, version: str) -> bool:
        """Check if ARM64 binary is available by constructing the download URL."""
        try:
            host = binary_config.get('host', '')
            remote_path = binary_config.get('remote_path', '')
            
            if not host or not remote_path:
                return False
            
            # Substitute common variables for ARM64 on different platforms
            arm64_platforms = [
                {'platform': 'darwin', 'arch': 'arm64', 'target_arch': 'arm64'},
                {'platform': 'linux', 'arch': 'arm64', 'target_arch': 'arm64'},
            ]
            
            for platform_info in arm64_platforms:
                # Construct potential binary URL
                test_path = remote_path.format(
                    name=package_name,
                    version=version,
                    platform=platform_info['platform'],
                    arch=platform_info['arch'],
                    target_arch=platform_info['target_arch'],
                    node_abi='node-v' + '108',  # Common ABI version
                    **platform_info
                )
                
                binary_url = f"{host.rstrip('/')}/{test_path.lstrip('/')}"
                
                # Try to check if binary exists (HEAD request)
                try:
                    response = requests.head(binary_url, timeout=3)
                    if response.status_code == 200:
                        return True
                except:
                    continue
            
            return False
        except Exception:
            return False
    
    def _check_github_releases_for_arm64(self, package_name: str) -> bool:
        """Check GitHub releases for ARM64 prebuilt binaries."""
        try:
            # Try to find GitHub repository from npm registry
            registry_url = f"https://registry.npmjs.org/{package_name}"
            response = requests.get(registry_url, timeout=5)
            
            if response.status_code != 200:
                return False
            
            data = response.json()
            repository = data.get('repository', {})
            
            if isinstance(repository, dict):
                repo_url = repository.get('url', '')
            elif isinstance(repository, str):
                repo_url = repository
            else:
                return False
            
            # Extract GitHub repo info
            if 'github.com' in repo_url:
                # Parse GitHub URL to get owner/repo
                github_match = re.search(r'github\.com[:/]([^/]+)/([^/.]+)', repo_url)
                if github_match:
                    owner, repo = github_match.groups()
                    
                    # Check GitHub releases API for ARM64 assets
                    releases_url = f"https://api.github.com/repos/{owner}/{repo}/releases/latest"
                    try:
                        releases_response = requests.get(releases_url, timeout=5)
                        if releases_response.status_code == 200:
                            release_data = releases_response.json()
                            assets = release_data.get('assets', [])
                            
                            # Look for ARM64 assets
                            arm64_assets = [
                                asset for asset in assets 
                                if any(indicator in asset.get('name', '').lower() 
                                      for indicator in ['arm64', 'aarch64', 'darwin-arm64', 'linux-arm64'])
                            ]
                            
                            return len(arm64_assets) > 0
                    except:
                        pass
            
            return False
        except Exception:
            return False