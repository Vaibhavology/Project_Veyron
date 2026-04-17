# Contributing to Project Veyron

Thank you for your interest in contributing to Project Veyron! We welcome contributions from the community and are grateful for any help to improve the project.

## 📋 Code of Conduct

This project adheres to a code of conduct. By participating, you are expected to uphold this code:
- Be respectful and inclusive
- Welcome people from all backgrounds
- Focus on constructive feedback
- Report unacceptable behavior to the maintainers

## 🐛 Reporting Bugs

Before creating bug reports, check the issue list as you might find out that you don't need to create one. When you are creating a bug report, please include as many details as possible:

- **Use a clear, descriptive title**
- **Describe the exact steps that reproduce the problem**
- **Provide specific examples to demonstrate the steps**
- **Describe the behavior you observed after following the steps**
- **Explain which behavior you expected to see instead**
- **Include screenshots if applicable**
- **Include your environment details** (OS, Python version, relevant package versions)

## ✨ Suggesting Enhancements

Enhancement suggestions are tracked as GitHub issues. When creating an enhancement suggestion, please include:

- **Use a clear, descriptive title**
- **Provide a detailed description of the suggested enhancement**
- **Provide specific examples to demonstrate the enhancement**
- **Describe the current behavior and expected behavior**
- **Explain why this enhancement would be useful**

## 🔧 Pull Requests

- Fill in the required template
- Follow the Python style guides (PEP 8)
- Include appropriate test coverage
- Update documentation as needed
- End all files with a newline

### Development Setup

1. **Fork the repository**
   ```bash
   git clone https://github.com/yourusername/project-veyron.git
   cd project-veyron
   ```

2. **Create a virtual environment**
   ```bash
   python -m venv venv
   source venv/bin/activate  # On Windows: venv\Scripts\activate
   ```

3. **Install development dependencies**
   ```bash
   pip install -r requirements.txt
   pip install pytest black flake8  # Development tools
   ```

4. **Create a feature branch**
   ```bash
   git checkout -b feature/your-feature-name
   ```

5. **Make your changes and test**
   ```bash
   # Run tests
   pytest
   
   # Format code
   black .
   
   # Check for style issues
   flake8 .
   ```

6. **Commit your changes**
   ```bash
   git add .
   git commit -m "Add your descriptive commit message"
   ```

7. **Push to your fork**
   ```bash
   git push origin feature/your-feature-name
   ```

8. **Open a Pull Request**

### Commit Message Guidelines

- Use the present tense ("Add feature" not "Added feature")
- Use the imperative mood ("Move cursor to..." not "Moves cursor to...")
- Limit the first line to 72 characters or less
- Reference issues and pull requests liberally after the first line

Example:
```
Add drowsiness detection algorithm

Implement a new algorithm for detecting drowsy drivers based on eye
aspect ratio and blink patterns. This addresses issue #42.

- Add new detection parameters
- Update threshold values
- Add unit tests
```

## 🎯 Styleguides

### Python Style Guide

We follow PEP 8 with some modifications:

```python
# Good
def calculate_eye_aspect_ratio(eye):
    """Calculate the eye aspect ratio."""
    A = distance(eye[1], eye[5])
    B = distance(eye[2], eye[4])
    C = distance(eye[0], eye[3])
    
    ear = (A + B) / (2.0 * C)
    return ear


# Bad
def calc_ear(e):
    # Calculate eye aspect ratio
    a = distance(e[1], e[5])
    b = distance(e[2], e[4])
    c = distance(e[0], e[3])
    return (a + b) / (2.0 * c)
```

### Documentation Style Guide

- Use clear, simple language
- Include code examples where relevant
- Update README.md if making user-facing changes
- Add docstrings to all functions and classes

### Arduino/C++ Style Guide

- Use camelCase for functions and variables
- Use UPPER_CASE for constants
- Comment complex logic clearly
- Keep lines under 100 characters where possible

## 🧪 Testing

- Write tests for new features
- Update existing tests if needed
- Ensure all tests pass before submitting PR
- Test both the happy path and edge cases

## 📚 Documentation

When contributing new features, please include:
- Updated README.md with any new setup steps
- Docstrings in your code
- Comments for complex logic
- Example usage if applicable

## 🔄 Review Process

1. A maintainer will review your PR
2. Changes might be requested
3. Once approved, your PR will be merged
4. You'll be credited in the project

## ❓ Questions?

- Check existing documentation
- Search existing issues and Pull Requests
- Open a new issue with your question

## 📄 License

By contributing, you agree that your contributions will be licensed under its MIT License.

---

Thank you for contributing to Project Veyron! 🎉
