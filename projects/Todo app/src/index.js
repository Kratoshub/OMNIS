const appRoot = document.getElementById('root');

if (ReactDOM.createRoot) {
  ReactDOM.createRoot(appRoot).render(React.createElement(window.TodoApp));
} else {
  ReactDOM.render(React.createElement(window.TodoApp), appRoot);
}
