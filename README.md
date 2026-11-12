# Sudoku Game Solver & GUI

## 📋 Overview
This project is a desktop application designed to implement, solve, and interact with a Sudoku game using three different algorithmic approaches via a graphical user interface (GUI). It allows users to test different difficulty presets (Easy, Medium, Hard) and seamlessly switch between algorithm implementations to evaluate their performance and behavior.

---

## 📁 Project Structure

```text
├── Algorithms/          # Implementation of the 3 Sudoku-solving algorithms
│   ├── algo_one.py
│   ├── algo_two.py
│   └── algo_three.py
├── Gui/                 # Desktop application interface and navigation
│   ├── app.py           # Main Sudoku GUI window and layout manager
│   └── components.py    # UI elements, grid layout, and buttons
├── presets/             # Sudoku game level mockups for varying start states
│   ├── easy.json        # Easy difficulty Sudoku puzzle mockup
│   ├── medium.json      # Medium difficulty Sudoku puzzle mockup
│   └── hard.json        # Hard difficulty Sudoku puzzle mockup
└── main.py              # Entry point to launch the Sudoku application
```

---

## 🛠️ File Breakdown & What We Did

1. **`Algorithms/`**: 
   * Contains the clean, modular backend logic for the **3 implemented Sudoku-solving algorithms** (e.g., Backtracking, Constraint Satisfaction, etc.). Each algorithm is structured independently to allow easy evaluation, debugging, and integration with the game board states.
2. **`Gui/`**: 
   * Built as a responsive Desktop App tailored for Sudoku. It features intuitive navigation buttons allowing the user to switch between the different solving algorithms on the fly, visualize execution steps, and interact with the puzzle grid in real time.
3. **`presets/`**: 
   * Contains Sudoku level configuration mockups (`easy`, `medium`, `hard`). These JSON files dictate the initial puzzle state of the grid when starting a session, allowing for scalable difficulty testing.
4. **`main.py`**: 
   * The central execution file. Running this file initializes the application window, loads configuration presets, and boots up the GUI framework.

---

## 👥 Team Members

| Member Name | Student ID / Role | Contributions |
| :--- | :--- | :--- |
| **Mazen Emad** | Lead Developer | Algorithm implementation, backend architecture, and core logic |
| *[Member Name 2]* | GUI Developer | Desktop application layout, button navigation, and UI integration |
| *[Member Name 3]* | Level Designer / QA | Preset mockups (`easy`, `medium`, `hard`) and system testing |

---

## 🚀 How to Run the Project

1. Ensure you have Python installed on your system.
2. Clone or download the repository to your local machine.
3. Navigate to the project root directory in your terminal.
4. Run the application using the main script:
   ```bash
   python main.py
   ```
