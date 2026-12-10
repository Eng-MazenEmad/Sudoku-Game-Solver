import tkinter as tk
from gui import SudokuApp

# opens the window
def main():
    root = tk.Tk()
    SudokuApp(root)
    root.mainloop()


if __name__ == "__main__":
    main()