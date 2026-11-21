#!/usr/bin/env bash
set -euo pipefail

# Navigate to the repository root
cd "$(dirname "$0")"

# Read required Python version
PYTHON_VERSION=$(cat .python-version)

# Configure pyenv location
export PYENV_ROOT="${PYENV_ROOT:-$HOME/.pyenv}" # if variable is set use it, otherwise default to $HOME/.pyenv
export PATH="$PYENV_ROOT/bin:$PATH"

# Check if pyenv is installed
if ! command -v pyenv >/dev/null 2>&1; then
    echo "pyenv not found. Installing pyenv..."

    git clone --branch v2.8.15 --depth 1 \
        https://github.com/pyenv/pyenv.git "$PYENV_ROOT"
else
    echo "pyenv is already installed."
fi

# Check if the required Python version is installed
if ! pyenv prefix "$PYTHON_VERSION" >/dev/null 2>&1; then
    echo "Installing Python $PYTHON_VERSION..."
    pyenv install "$PYTHON_VERSION"
else
    echo "Python $PYTHON_VERSION is already installed."
fi

# Select the required Python version
export PYENV_VERSION="$PYTHON_VERSION"

# Create a virtual environment if one does not exist
if [ ! -d .venv ]; then
    echo "Creating virtual environment..."
    pyenv exec python -m venv .venv
else
    echo "Virtual environment already exists."
fi

# Verify that the existing environment has the right version
INSTALLED_VERSION=$(.venv/bin/python -c \
    "import platform; print(platform.python_version())")

if [ "$INSTALLED_VERSION" != "$PYTHON_VERSION" ]; then
    echo "Virtual environment Python version mismatch."
    echo "Recreate .venv before continuing."
    exit 1
fi

# Update pip
.venv/bin/python -m pip install --upgrade pip

# Install dependencies
echo "Installing project dependencies..."
.venv/bin/python -m pip install -r requirements.txt

# Verify dependencies
.venv/bin/python -m pip check
.venv/bin/python -c "import numpy; from scipy import signal"

# Display environment information
echo ""
echo "Environment setup complete."
.venv/bin/python --version
echo "To activate: source .venv/bin/activate"