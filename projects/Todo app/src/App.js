const TodoApp = () => {
  const [todos, setTodos] = React.useState([]);
  const [newTodo, setNewTodo] = React.useState('');

  const handleAddTodo = () => {
    const value = newTodo.trim();

    if (!value) {
      return;
    }

    setTodos((previousTodos) => [...previousTodos, { text: value, completed: false }]);
    setNewTodo('');
  };

  const handleToggleTodo = (index) => {
    setTodos((previousTodos) =>
      previousTodos.map((todo, todoIndex) =>
        todoIndex === index ? { ...todo, completed: !todo.completed } : todo,
      ),
    );
  };

  const handleDeleteTodo = (index) => {
    setTodos((previousTodos) => previousTodos.filter((_, todoIndex) => todoIndex !== index));
  };

  return React.createElement(
    'div',
    { className: 'todo-app' },
    React.createElement('h1', null, 'Todo App'),
    React.createElement(
      'div',
      { className: 'todo-input-row' },
      React.createElement('input', {
        type: 'text',
        value: newTodo,
        onChange: (event) => setNewTodo(event.target.value),
        placeholder: 'Add a new todo',
        'aria-label': 'Add a new todo',
      }),
      React.createElement('button', { type: 'button', onClick: handleAddTodo }, 'Add Todo'),
    ),
    React.createElement(
      'ul',
      { className: 'todo-list' },
      ...todos.map((todo, index) =>
        React.createElement(
          'li',
          { key: `${todo.text}-${index}`, className: 'todo-item' },
          React.createElement(
            'span',
            {
              className: todo.completed ? 'todo-text completed' : 'todo-text',
              onClick: () => handleToggleTodo(index),
              role: 'button',
              tabIndex: 0,
              onKeyDown: (event) => {
                if (event.key === 'Enter' || event.key === ' ') {
                  event.preventDefault();
                  handleToggleTodo(index);
                }
              },
            },
            todo.text,
          ),
          React.createElement(
            'button',
            { type: 'button', className: 'delete-button', onClick: () => handleDeleteTodo(index) },
            'Delete',
          ),
        ),
      ),
    ),
  );
};

window.TodoApp = TodoApp;
