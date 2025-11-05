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
Base classes and utilities for Graviton Dependency Checker (GDC)
"""

import requests
import time
import secrets
from abc import ABC, abstractmethod
from typing import Dict, List, Tuple
from dataclasses import dataclass


@dataclass
class PackageResult:
    """Data class for package compatibility results."""
    name: str
    current_version: str
    latest_version: str
    status: str
    remarks: str = None
    programming_language: str = None


class NetworkUtils:
    """Utility class for network operations with retry logic."""
    
    @staticmethod
    def make_request_with_backoff(url: str, max_retries: int = 3, timeout: int = 5) -> str:
        """Make HTTP request with exponential backoff retry logic."""
        for attempt in range(max_retries):
            try:
                response = requests.get(url, timeout=timeout)
                response.raise_for_status()  # Raises an HTTPError for bad responses
                return response.text
            except requests.exceptions.RequestException as e:
                if attempt == max_retries - 1:  # Last attempt
                    raise e
                
                # Exponential backoff: 1s, 2s, 4s with jitter
                wait_time = (2 ** attempt) + (secrets.randbelow(1000) / 1000.0)
                time.sleep(wait_time)
    
    @staticmethod
    def make_request(url: str, timeout: int = 5):
        """Make a simple HTTP request and return the response object."""
        response = requests.get(url, timeout=timeout)
        response.raise_for_status()
        return response


class BasePackageChecker(ABC):
    """Abstract base class for package compatibility checkers."""
    
    def __init__(self):
        self.network = NetworkUtils()
    
    @abstractmethod
    def parse_dependencies(self, file_path: str) -> List[Tuple[str, str]]:
        """Parse dependency file and return list of (package_name, version_spec) tuples."""
        pass
    
    @abstractmethod
    def check_package_compatibility(self, package_name: str, current_version: str = "") -> PackageResult:
        """Check ARM64 compatibility for a specific package."""
        pass
    
    @property
    @abstractmethod
    def programming_language(self) -> str:
        """Return the programming language identifier."""
        pass
    
    def process_dependencies(self, file_path: str) -> List[PackageResult]:
        """Process all dependencies in a file and return compatibility results."""
        dependencies = self.parse_dependencies(file_path)
        results = []
        
        for i, (package_name, current_version) in enumerate(dependencies, 1):
            print(f"[{i}/{len(dependencies)}] Checking {package_name}...", end=' ')
            
            try:
                result = self.check_package_compatibility(package_name, current_version)
                result.programming_language = self.programming_language
                results.append(result)
                print(f"{result.status}")
                
                # Be nice to APIs
                time.sleep(0.2)
                
            except Exception as e:
                error_result = PackageResult(
                    name=package_name,
                    current_version=current_version,
                    latest_version='Unknown',
                    status='Error',
                    remarks=str(e),
                    programming_language=self.programming_language
                )
                results.append(error_result)
                print(f"Error: {str(e)}")
        
        return results