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
Go Package Checker for ARM64 Compatibility

This module checks Go modules and packages for ARM64 compatibility by analyzing:
- go.mod files for module dependencies
- Go module proxy API for platform support
- Binary distribution availability for different architectures
- Known ARM64-compatible Go packages
"""

import json
import re
from typing import List, Dict, Any, Optional, Tuple
from urllib.parse import quote

from .base import BasePackageChecker, PackageResult, NetworkUtils


class GoPackageChecker(BasePackageChecker):
    """Checker for Go packages and modules."""
    
    @property
    def programming_language(self) -> str:
        """Return the programming language identifier."""
        return "golang"
    
    def __init__(self):
        super().__init__()
        
        # Go module proxy URLs
        self.proxy_urls = [
            "https://proxy.golang.org",
            "https://goproxy.io",
            "https://goproxy.cn"
        ]
        
        # Known ARM64-compatible Go packages
        self.known_compatible = {
            # Standard library and core packages
            "std", "cmd", "runtime", "fmt", "os", "net", "http",
            
            # Popular ARM64-compatible packages
            "github.com/gin-gonic/gin",
            "github.com/gorilla/mux", 
            "github.com/labstack/echo",
            "github.com/sirupsen/logrus",
            "github.com/spf13/cobra",
            "github.com/spf13/viper",
            "go.uber.org/zap",
            "github.com/stretchr/testify",
            "github.com/golang/protobuf",
            "google.golang.org/protobuf",
            "google.golang.org/grpc",
            "github.com/go-redis/redis",
            "gorm.io/gorm",
            "github.com/jinzhu/gorm",
            "github.com/lib/pq",
            "github.com/go-sql-driver/mysql",
            "go.mongodb.org/mongo-driver",
            "github.com/elastic/go-elasticsearch",
            "k8s.io/client-go",
            "github.com/docker/docker",
            "github.com/aws/aws-sdk-go",
            "cloud.google.com/go",
            "github.com/Azure/azure-sdk-for-go",
        }
        
        # Packages known to have architecture-specific issues
        self.known_incompatible = {
            # Packages with known ARM64 compatibility issues
            "github.com/ebitengine/purego",  # x86-specific assembly optimizations
            "github.com/klauspost/cpuid",    # CPU-specific feature detection
            "github.com/intel/gmmlib",       # Intel-specific graphics library
            "github.com/shirou/gopsutil/v3/cpu",  # May have x86-specific CPU detection
        }
        
        # CGO-dependent packages that may need special attention
        self.cgo_packages = {
            "github.com/mattn/go-sqlite3",
            "github.com/go-sql-driver/mysql",
            "github.com/lib/pq",
        }

    def detect_file_type(self, file_path: str) -> bool:
        """Detect if this is a Go dependency file."""
        filename = file_path.lower()
        return (
            filename.endswith('go.mod') or
            filename.endswith('go.sum') or
            'go.mod' in filename
        )

    def parse_dependencies(self, file_path: str) -> List[Tuple[str, str]]:
        """Parse Go module dependencies from go.mod file."""
        dependencies = []
        
        try:
            with open(file_path, 'r', encoding='utf-8') as f:
                content = f.read()
            
            # Parse go.mod file
            if file_path.endswith('go.mod') or file_path.endswith('.mod'):
                raw_deps = self._parse_go_mod(content)
            elif file_path.endswith('go.sum') or file_path.endswith('.sum'):
                raw_deps = self._parse_go_sum(content)
            else:
                raw_deps = []
            
            # Convert to tuple format expected by base class, with validation
            dependencies = []
            for dep in raw_deps:
                name = dep.get('name', '').strip()
                version = dep.get('version', '').strip()
                
                # Skip invalid entries
                if not name or not version or name in ['(', ')', '{', '}']:
                    continue
                
                # Skip if name doesn't look like a valid Go module
                if not ('/' in name or '.' in name or name in ['std', 'builtin']):
                    # Only allow simple names if they're known stdlib packages
                    stdlib_simple = ['fmt', 'os', 'io', 'net', 'log', 'time', 'math', 'sort', 'sync']
                    if name not in stdlib_simple:
                        continue
                
                dependencies.append((name, version))
            
        except Exception as e:
            print(f"Error parsing {file_path}: {e}")
        
        return dependencies

    def _parse_go_mod(self, content: str) -> List[Dict[str, Any]]:
        """Parse go.mod file content."""
        dependencies = []
        
        # Remove comments
        lines = []
        for line in content.split('\n'):
            # Remove inline comments
            if '//' in line:
                line = line[:line.index('//')]
            lines.append(line.strip())
        
        content = '\n'.join(lines)
        
        # Parse all require blocks (there can be multiple)
        require_pattern = r'require\s*\(\s*(.*?)\s*\)'
        for require_match in re.finditer(require_pattern, content, re.DOTALL):
            require_block = require_match.group(1)
            dependencies.extend(self._parse_require_block(require_block))
        
        # Parse single require statements
        single_require_pattern = r'require\s+([^\s]+)\s+([^\s]+)'
        for match in re.finditer(single_require_pattern, content):
            module = match.group(1)
            version = match.group(2)
            dependencies.append({
                'name': module,
                'version': version,
                'type': 'require'
            })
        
        return dependencies

    def _parse_require_block(self, block: str) -> List[Dict[str, Any]]:
        """Parse the require block content."""
        dependencies = []
        
        for line in block.split('\n'):
            line = line.strip()
            if not line:
                continue
            
            # Skip lines that don't look like module declarations
            if line.startswith('//') or line in ['(', ')', '{', '}']:
                continue
            
            # Parse module version line
            parts = line.split()
            if len(parts) >= 2:
                module = parts[0]
                version = parts[1]
                
                # Skip if module name looks invalid (contains only special chars)
                if not module or module in ['(', ')', '{', '}'] or module.startswith('//'):
                    continue
                
                # Handle indirect dependencies
                is_indirect = 'indirect' in line
                
                dependencies.append({
                    'name': module,
                    'version': version,
                    'type': 'indirect' if is_indirect else 'direct'
                })
        
        return dependencies

    def _parse_go_sum(self, content: str) -> List[Dict[str, Any]]:
        """Parse go.sum file content."""
        dependencies = []
        seen_modules = set()
        
        for line in content.split('\n'):
            line = line.strip()
            if not line:
                continue
            
            parts = line.split()
            if len(parts) >= 2:
                module = parts[0]
                version = parts[1]
                
                # Extract version without /go.mod suffix
                if version.endswith('/go.mod'):
                    version = version[:-7]
                
                # Only add unique modules
                if module not in seen_modules:
                    dependencies.append({
                        'name': module,
                        'version': version,
                        'type': 'sum'
                    })
                    seen_modules.add(module)
        
        return dependencies

    def check_package_compatibility(self, package_name: str, current_version: str = "") -> PackageResult:
        """Check ARM64 compatibility for a Go package."""
        
        # Check if it's a known compatible package
        if package_name in self.known_compatible:
            return PackageResult(
                name=package_name,
                programming_language=self.programming_language,
                current_version=current_version,
                latest_version="",
                status="Compatible (Known ARM64-compatible package)"
            )
        
        # Check if it's a known incompatible package
        if package_name in self.known_incompatible:
            return PackageResult(
                name=package_name,
                programming_language=self.programming_language,
                current_version=current_version,
                latest_version="",
                status="Potentially Incompatible (Known issues with ARM64)"
            )
        
        # Check standard library
        if self._is_standard_library(package_name):
            return PackageResult(
                name=package_name,
                programming_language=self.programming_language,
                current_version=current_version,
                latest_version="",
                status="Compatible (Go standard library)"
            )
        
        # Default assessment based on package characteristics
        return self._assess_package_compatibility(package_name, current_version)

    def _is_standard_library(self, package_name: str) -> bool:
        """Check if package is part of Go standard library."""
        stdlib_prefixes = [
            "archive/", "bufio", "builtin", "bytes", "compress/", "container/",
            "context", "crypto/", "database/", "debug/", "embed", "encoding/",
            "errors", "expvar", "flag", "fmt", "go/", "hash/", "html/", "image/",
            "index/", "io", "log", "math", "mime", "net/", "os", "path", "plugin",
            "reflect", "regexp", "runtime", "sort", "strconv", "strings", "sync",
            "syscall", "testing", "text/", "time", "unicode", "unsafe"
        ]
        
        # Check if it's a direct stdlib package or subpackage
        for prefix in stdlib_prefixes:
            if package_name == prefix.rstrip('/') or package_name.startswith(prefix):
                return True
        
        # Check for other common stdlib patterns
        return (
            ('.' not in package_name and '/' not in package_name) or  # Simple name like "fmt", "os"
            package_name.startswith('cmd/') or
            package_name == 'std'
        )

    def _get_module_info(self, module_name: str, version: str = "") -> Optional[Dict]:
        """Get module information from Go proxy."""
        
        for proxy_url in self.proxy_urls:
            try:
                # Encode module name for URL
                encoded_module = quote(module_name, safe='')
                
                # Get latest version if not specified
                if not version or version == "latest":
                    latest_url = f"{proxy_url}/{encoded_module}/@latest"
                    response = NetworkUtils.make_request(latest_url, timeout=5)
                    if response:
                        latest_info = response.json()
                        version = latest_info.get('Version', '')
                
                if version:
                    # Get module info for specific version
                    info_url = f"{proxy_url}/{encoded_module}/@v/{version}.info"
                    response = NetworkUtils.make_request(info_url, timeout=5)
                    if response:
                        return response.json()
                
            except Exception as e:
                continue
        
        return None

    def _analyze_module_info(self, package_name: str, current_version: str, module_info: Dict) -> PackageResult:
        """Analyze module information for ARM64 compatibility."""
        
        # Check if module has CGO dependencies
        if package_name in self.cgo_packages:
            status = "Manual Verification Required (CGO package - verify native dependencies)"
        else:
            # Most Go packages are pure Go and ARM64 compatible
            status = "Compatible (Pure Go package)"
        
        return PackageResult(
            name=package_name,
            programming_language=self.programming_language,
            current_version=current_version,
            latest_version="",
            status=status
        )

    def _assess_package_compatibility(self, package_name: str, current_version: str) -> PackageResult:
        """Assess package compatibility based on characteristics."""
        
        # Check for architecture-specific indicators
        if any(indicator in package_name.lower() for indicator in ['x86', 'amd64', 'intel', 'sse', 'avx']):
            status = "Potentially Incompatible (Architecture-specific package name)"
        elif any(indicator in package_name.lower() for indicator in ['cpuid', 'cpu-features', 'arch-detect']):
            status = "Potentially Incompatible (CPU feature detection - may be x86-specific)"
        elif any(indicator in package_name.lower() for indicator in ['asm', 'assembly', 'simd']):
            status = "Potentially Incompatible (Assembly code - architecture-specific)"
        elif package_name.endswith('-lib') and 'example' in package_name:
            status = "Potentially Incompatible (Unknown/example package)"
        # Check for CGO indicators in package name
        elif any(indicator in package_name.lower() for indicator in ['sqlite', 'mysql', 'postgres', 'oracle']):
            status = "Manual Verification Required (Database driver - verify CGO ARM64 support)"
        elif any(indicator in package_name.lower() for indicator in ['crypto', 'hash', 'compress']):
            status = "Manual Verification Required (Crypto/compression - verify ARM64 optimizations)"
        elif 'github.com' in package_name or 'golang.org' in package_name:
            status = "Manual Verification Required (Popular Go package - verify ARM64 support)"
        else:
            status = "Manual Verification Required (Unknown Go package pattern)"
        
        return PackageResult(
            name=package_name,
            programming_language=self.programming_language,
            current_version=current_version,
            latest_version="",
            status=status
        )

    def _get_latest_version(self, package_name: str) -> str:
        """Get the latest version of a Go module from the proxy."""
        for proxy_url in self.proxy_urls:
            try:
                # Encode module name for URL
                encoded_module = quote(package_name, safe='')
                
                # Get latest version
                latest_url = f"{proxy_url}/{encoded_module}/@latest"
                response = NetworkUtils.make_request(latest_url, timeout=5)
                if response:
                    latest_info = response.json()
                    return latest_info.get('Version', '')
                
            except Exception as e:
                continue
        
        return ''  # Return empty string if unable to fetch

    def get_package_info_url(self, package_name: str) -> str:
        """Get URL for package information."""
        if package_name.startswith('github.com/'):
            return f"https://{package_name}"
        elif package_name.startswith('golang.org/x/'):
            return f"https://{package_name}"
        else:
            return f"https://pkg.go.dev/{package_name}"

    def get_status_explanation(self) -> Dict[str, str]:
        """Get explanations for different compatibility statuses."""
        return {
            "Compatible (Go standard library)": "Part of Go standard library, fully ARM64 compatible",
            "Compatible (Pure Go package)": "Pure Go code with no native dependencies",
            "Compatible (Known ARM64-compatible package)": "Verified to work on ARM64 architecture",
            "Compatible (Popular Go package)": "Well-maintained package likely to support ARM64",
            "Manual Verification Required (CGO package - verify native dependencies)": "Uses CGO - verify native dependencies support ARM64",
            "Potentially Incompatible (Known issues with ARM64)": "Known compatibility issues with ARM64",
            "Potentially Incompatible (Architecture-specific package name)": "Package name suggests x86/AMD64-specific functionality",
            "Potentially Incompatible (CPU feature detection - may be x86-specific)": "CPU feature detection that may not work on ARM64",
            "Potentially Incompatible (Assembly code - architecture-specific)": "Contains assembly code that may be architecture-specific",
            "Potentially Incompatible (Unknown/example package)": "Unknown or example package with uncertain ARM64 support",
            "Error": "Could not determine compatibility due to network or parsing errors"
        }