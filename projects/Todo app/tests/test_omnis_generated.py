import unittest
from unittest.mock import patch
from src.App import TodoApp

class TestTodoApp(unittest.TestCase):
    def test_add_todo(self):
        app = TodoApp()
        with patch('builtins.input', side_effect=['Task 1', ''] * 2):
            app.handleAddTodo()
            app.handleAddTodo()
            self.assertEqual(len(app.todos), 2)

    def test_toggle_todo(self):
        app = TodoApp()
        app.todos = [{'text': 'Task 1', 'completed': False}]
        app.handleToggleTodo(0)
        self.assertTrue(app.todos[0]['completed'])

    def test_delete_todo(self):
        app = TodoApp()
        app.todos = [{'text': 'Task 1', 'completed': False}]
        app.handleDeleteTodo(0)
        self.assertEqual(len(app.todos), 0)

if __name__ == '__main__':
    unittest.main()