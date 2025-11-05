#!/bin/bash
# Setup script for Graviton Dependency Checker (GDC) virtual environment

set -e

echo "🚀 Setting up Graviton Dependency Checker (GDC) virtual environment..."

# Check if Python 3 is available
if ! command -v python3 &> /dev/null; then
    echo "❌ Error: Python 3 is required but not installed."
    echo "Please install Python 3.10 or later and try again."
    exit 1
fi

# Check if Python 3.10 is available for virtual environment
if ! command -v python3.10 &> /dev/null; then
    echo "❌ Error: Python 3.10 is required for the virtual environment."
    echo "Please install Python 3.10 and try again."
    exit 1
fi

# Verify Python 3.10 version
PYTHON310_VERSION=$(python3.10 -c "import sys; print(f'{sys.version_info.major}.{sys.version_info.minor}')")
echo "📍 Found Python $PYTHON310_VERSION for virtual environment"

# Create virtual environment with Python 3.10
echo "📦 Creating virtual environment with Python 3.10..."
python3.10 -m venv venv

# Activate virtual environment
echo "🔧 Activating virtual environment..."
source venv/bin/activate

# Upgrade pip
echo "⬆️  Upgrading pip..."
pip install --upgrade pip

# Install the package in development mode
echo "📥 Installing GDC and dependencies..."
pip install -e .



echo ""
echo "✅ Setup complete!"
echo ""
echo "To use GDC:"
echo "  1. Activate the virtual environment:"
echo "     source venv/bin/activate"
echo ""
echo "  2. Run GDC with the 'gdc' command:"
echo "     gdc examples/requirements.txt"
echo "     gdc examples/package.json"
echo "     gdc examples/pom.xml"
echo ""
echo "  3. To deactivate the virtual environment:"
echo "     deactivate"
echo ""
echo "🎉 Happy dependency checking!"