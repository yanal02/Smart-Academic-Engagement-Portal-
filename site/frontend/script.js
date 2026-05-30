// Front‑end for the Smart Academic Engagement Portal
//
// This file defines a collection of React components that render the
// student, instructor and administrator interfaces described in the
// accompanying wireframes.  It communicates with the Python backend
// exposed in ``server.py`` via the Fetch API.  React and React
// Router are loaded from CDNs in ``index.html``.

(() => {
  const { BrowserRouter, Switch, Route, Link, Redirect, useHistory, useLocation } = ReactRouterDOM;

  /**
   * Root component.  Handles high‑level routing and user state.
   */
  function App() {
    const [user, setUser] = React.useState(() => {
      try {
        return JSON.parse(window.localStorage.getItem('user')) || null;
      } catch {
        return null;
      }
    });

    const logout = () => {
      window.localStorage.removeItem('user');
      window.localStorage.removeItem('csrf_token');
      setUser(null);
    };

    return (
      React.createElement(BrowserRouter, null,
        React.createElement(Switch, null,
          // Signup route accessible when not authenticated
          React.createElement(Route, { path: '/signup' },
            user ? React.createElement(Redirect, { to: '/' }) : React.createElement(Signup, { onSignup: setUser })
          ),
          React.createElement(Route, { path: '/login' },
            user ? React.createElement(Redirect, { to: '/' }) : React.createElement(Login, { onLogin: setUser })
          ),
          React.createElement(Route, { path: '/forgot-password' },
            user ? React.createElement(Redirect, { to: '/' }) : React.createElement(ForgotPassword, null)
          ),
          React.createElement(Route, { path: '/reset-password' },
            user ? React.createElement(Redirect, { to: '/' }) : React.createElement(ResetPassword, null)
          ),
          // Change password route.  Only accessible when logged in; otherwise redirect to login.
          React.createElement(Route, { path: '/change-password' },
            user
              ? React.createElement(ChangePassword, { user: user, setUser: setUser })
              : React.createElement(Redirect, { to: '/login' })
          ),
          // Root route (match all nested paths) - renders Layout when authenticated or landing page otherwise.
          React.createElement(Route, { path: '/' },
            user ? React.createElement(Layout, { user: user, setUser: setUser, onLogout: logout }) : React.createElement(Landing, null)
          )
        )
      )
    );
  }

  // Attach a global fetch wrapper to include CSRF token from localStorage on every request.
  (function() {
    const origFetch = window.fetch;
    window.fetch = function(input, init = {}) {
      const token = window.localStorage.getItem('csrf_token');
      if (token) {
        init.headers = init.headers || {};
        // If headers is a Headers object, convert to plain object for injection
        if (init.headers instanceof Headers) {
          const newHeaders = {};
          for (const pair of init.headers.entries()) {
            newHeaders[pair[0]] = pair[1];
          }
          init.headers = newHeaders;
        }
        init.headers['X-CSRF-Token'] = token;
      }
      return origFetch(input, init);
    };
  })();

  /**
   * Login page component.  Presents a simple form and calls the
   * ``/api/login`` endpoint when submitted.  On success, the user
   * object is persisted to localStorage and passed upstream via
   * ``onLogin``.
   */
  function Login({ onLogin }) {
    const [username, setUsername] = React.useState('');
    const [password, setPassword] = React.useState('');
    const [error, setError] = React.useState('');
    const [isSubmitting, setIsSubmitting] = React.useState(false);
    const history = useHistory();

    // If the browser lands on /login after a successful login, immediately
    // recover by redirecting to the correct page from localStorage.
    React.useEffect(() => {
      try {
        const storedUser = JSON.parse(window.localStorage.getItem('user') || 'null');
        if (storedUser) {
          history.replace(storedUser.needs_password_change ? '/change-password' : '/');
        }
      } catch {
        // Ignore corrupted localStorage data and let the user log in again.
      }
    }, [history]);

    const handleSubmit = async (e) => {
      e.preventDefault();
      if (isSubmitting) return;
      setError('');
      setIsSubmitting(true);
      try {
        const res = await fetch('/api/login', {
          method: 'POST',
          headers: { 'Content-Type': 'application/json' },
          body: JSON.stringify({ username: username.trim(), password })
        });
        const data = await res.json();
        if (!res.ok || data.status !== 'ok') {
          setError(data.message || 'Login failed');
          return;
        }

        const user = data.user;
        window.localStorage.setItem('user', JSON.stringify(user));
        if (data.csrf_token) {
          window.localStorage.setItem('csrf_token', data.csrf_token);
        }
        onLogin(user);

        // Use a hard navigation so the UI cannot remain stuck on /login after
        // the session is already established.
        const nextPath = user.needs_password_change ? '/change-password' : '/';
        window.location.replace(nextPath);
      } catch (err) {
        setError('Login failed');
      } finally {
        setIsSubmitting(false);
      }
    };

    return (
      React.createElement('div', { className: 'login-page', style: { maxWidth: '400px', margin: '80px auto' } },
        React.createElement('h2', null, 'Login'),
        error && React.createElement('div', { className: 'message error' }, error),
        React.createElement('form', { onSubmit: handleSubmit },
          React.createElement('div', { className: 'form-group' },
            React.createElement('label', null, 'Username'),
            React.createElement('input', {
              type: 'text',
              value: username,
              onChange: e => setUsername(e.target.value),
              required: true
            })
          ),
          React.createElement('div', { className: 'form-group' },
            React.createElement('label', null, 'Password'),
            React.createElement('input', {
              type: 'password',
              value: password,
              onChange: e => setPassword(e.target.value),
              required: true
            })
          ),
          React.createElement('button', { type: 'submit', className: 'button', style: { width: '100%' }, disabled: isSubmitting }, isSubmitting ? 'Logging in…' : 'Login')
        ),
        // Signup link
        React.createElement('p', { style: { textAlign: 'center', marginTop: '10px' } },
          'Don\'t have an account? ',
          React.createElement(Link, { to: '/signup', style: { color: '#e53935', textDecoration: 'underline' } }, 'Sign up')
        ),
        React.createElement('p', { style: { textAlign: 'center', marginTop: '5px' } },
          React.createElement(Link, { to: '/forgot-password', style: { color: '#e53935', textDecoration: 'underline' } }, 'Forgot password?')
        )
      )
    );
  }

  /** Signup page component. Allows new students to register. */
  function Signup({ onSignup }) {
    const [username, setUsername] = React.useState('');
    const [password, setPassword] = React.useState('');
    const [confirm, setConfirm] = React.useState('');
    const [fullName, setFullName] = React.useState('');
    const [studentId, setStudentId] = React.useState('');
    const [email, setEmail] = React.useState('');
    const [agree, setAgree] = React.useState(false);
    const [departmentId, setDepartmentId] = React.useState('');
    const [departments, setDepartments] = React.useState([]);
    const [error, setError] = React.useState('');
    const [message, setMessage] = React.useState('');
    const history = useHistory();

    // Load departments on mount
    React.useEffect(() => {
      fetch('/api/departments')
        .then(res => res.json())
        .then(data => {
          if (data.status === 'ok') setDepartments(data.departments);
        });
    }, []);

    const handleSubmit = (e) => {
      e.preventDefault();
      setError('');
      setMessage('');
      // Validate matching passwords
      if (password !== confirm) {
        setError('Passwords do not match');
        return;
      }
      // Ensure all fields provided
      if (!username.trim() || !fullName.trim() || !studentId.trim() || !email.trim() || !password || !confirm) {
        setError('Please fill in all required fields');
        return;
      }
      if (!agree) {
        setError('You must agree to the terms and conditions');
        return;
      }
      const payload = {
        username: username.trim(),
        password,
        confirm_password: confirm,
        full_name: fullName.trim(),
        student_id: studentId.trim(),
        email: email.trim(),
        agree_terms: agree,
        department_id: departmentId || null
      };
      fetch('/api/signup', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify(payload)
      })
        .then(res => res.json())
        .then(data => {
          if (data.status === 'ok') {
            setMessage('Account created successfully');
            if (data.user) {
              window.localStorage.setItem('user', JSON.stringify(data.user));
              onSignup(data.user);
              history.push('/');
            } else {
              history.push('/login');
            }
          } else {
            setError(data.message || 'Signup failed');
          }
        })
        .catch(() => setError('Signup failed'));
    };

    return (
      React.createElement('div', { className: 'signup-page', style: { maxWidth: '500px', margin: '40px auto' } },
        React.createElement('h2', null, 'Create Account'),
        message && React.createElement('div', { className: 'message' }, message),
        error && React.createElement('div', { className: 'message error' }, error),
        React.createElement('form', { onSubmit: handleSubmit },
          React.createElement('div', { className: 'form-group' },
            React.createElement('label', null, 'Username'),
            React.createElement('input', {
              type: 'text',
              value: username,
              onChange: e => setUsername(e.target.value),
              required: true
            })
          ),
          React.createElement('div', { className: 'form-group' },
            React.createElement('label', null, 'Full Name'),
            React.createElement('input', {
              type: 'text',
              value: fullName,
              onChange: e => setFullName(e.target.value),
              required: true
            })
          ),
          React.createElement('div', { className: 'form-group' },
            React.createElement('label', null, 'Student ID'),
            React.createElement('input', {
              type: 'text',
              value: studentId,
              onChange: e => setStudentId(e.target.value),
              required: true
            })
          ),
          React.createElement('div', { className: 'form-group' },
            React.createElement('label', null, 'Email'),
            React.createElement('input', {
              type: 'email',
              value: email,
              onChange: e => setEmail(e.target.value),
              required: true
            })
          ),
          React.createElement('div', { className: 'form-group' },
            React.createElement('label', null, 'Password'),
            React.createElement('input', {
              type: 'password',
              value: password,
              onChange: e => setPassword(e.target.value),
              required: true,
              placeholder: 'At least 6 chars, 1 uppercase & special'
            })
          ),
          React.createElement('div', { className: 'form-group' },
            React.createElement('label', null, 'Confirm Password'),
            React.createElement('input', {
              type: 'password',
              value: confirm,
              onChange: e => setConfirm(e.target.value),
              required: true
            })
          ),
          React.createElement('div', { className: 'form-group' },
            React.createElement('label', null, 'Department (optional)'),
            React.createElement('select', {
              value: departmentId,
              onChange: e => setDepartmentId(e.target.value)
            },
              React.createElement('option', { value: '' }, 'Select department'),
              departments.map(dept => React.createElement('option', { key: dept.id, value: dept.id }, dept.name))
            )
          ),
          React.createElement('div', { className: 'form-group', style: { display: 'flex', alignItems: 'center' } },
            React.createElement('input', {
              type: 'checkbox',
              checked: agree,
              onChange: e => setAgree(e.target.checked),
              id: 'agree-terms'
            }),
            React.createElement('label', { htmlFor: 'agree-terms', style: { marginLeft: '8px' } }, 'I agree to the terms and conditions')
          ),
          React.createElement('button', { type: 'submit', className: 'button', style: { width: '100%' } }, 'Sign Up')
        ),
        React.createElement('p', { style: { textAlign: 'center', marginTop: '10px' } },
          'Already have an account? ',
          React.createElement(Link, { to: '/login', style: { color: '#e53935', textDecoration: 'underline' } }, 'Login')
        )
      )
    );
  }

  /** Forgot Password page. Allows user to request a password reset token by username or email. */
  function ForgotPassword() {
    const [identifier, setIdentifier] = React.useState('');
    const [message, setMessage] = React.useState('');
    const [error, setError] = React.useState('');
    const handleSubmit = (e) => {
      e.preventDefault();
      setMessage('');
      setError('');
      fetch('/api/forgot_password', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ username: identifier, email: identifier })
      })
        .then(res => res.json())
        .then(data => {
          if (data.status === 'ok') {
            if (data.token) {
              // Provide instructions with token (for demonstration)
              setMessage(`Reset token generated. Use it in the reset page: ${data.token}`);
            } else {
              setMessage('If your account exists a reset link has been sent.');
            }
          } else {
            setError(data.message || 'Request failed');
          }
        })
        .catch(() => setError('Request failed'));
    };
    return (
      React.createElement('div', { className: 'forgot-page', style: { maxWidth: '400px', margin: '80px auto' } },
        React.createElement('h2', null, 'Forgot Password'),
        error && React.createElement('div', { className: 'message error' }, error),
        message && React.createElement('div', { className: 'message success' }, message),
        React.createElement('form', { onSubmit: handleSubmit },
          React.createElement('div', { className: 'form-group' },
            React.createElement('label', null, 'Username or Email'),
            React.createElement('input', {
              type: 'text',
              value: identifier,
              onChange: e => setIdentifier(e.target.value),
              required: true
            })
          ),
          React.createElement('button', { type: 'submit', className: 'button', style: { width: '100%' } }, 'Request reset')
        ),
        React.createElement('p', { style: { textAlign: 'center', marginTop: '10px' } },
          React.createElement(Link, { to: '/login', style: { color: '#e53935', textDecoration: 'underline' } }, 'Back to login')
        )
      )
    );
  }

  /** Reset Password page. Uses token query param to reset the password. */
  function ResetPassword() {
    const query = new URLSearchParams(useLocation().search);
    const token = query.get('token') || '';
    const [newPwd, setNewPwd] = React.useState('');
    const [confirmPwd, setConfirmPwd] = React.useState('');
    const [message, setMessage] = React.useState('');
    const [error, setError] = React.useState('');
    const handleSubmit = (e) => {
      e.preventDefault();
      setMessage('');
      setError('');
      if (newPwd !== confirmPwd) {
        setError('Passwords do not match');
        return;
      }
      fetch('/api/reset_password', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ token, new_password: newPwd, confirm_password: confirmPwd })
      })
        .then(res => res.json())
        .then(data => {
          if (data.status === 'ok') {
            setMessage('Password updated successfully. You may now log in.');
          } else {
            setError(data.message || 'Password reset failed');
          }
        })
        .catch(() => setError('Password reset failed'));
    };
    return (
      React.createElement('div', { className: 'reset-page', style: { maxWidth: '400px', margin: '80px auto' } },
        React.createElement('h2', null, 'Reset Password'),
        error && React.createElement('div', { className: 'message error' }, error),
        message && React.createElement('div', { className: 'message success' }, message),
        React.createElement('form', { onSubmit: handleSubmit },
          React.createElement('div', { className: 'form-group' },
            React.createElement('label', null, 'New Password'),
            React.createElement('input', {
              type: 'password',
              value: newPwd,
              onChange: e => setNewPwd(e.target.value),
              required: true
            })
          ),
          React.createElement('div', { className: 'form-group' },
            React.createElement('label', null, 'Confirm Password'),
            React.createElement('input', {
              type: 'password',
              value: confirmPwd,
              onChange: e => setConfirmPwd(e.target.value),
              required: true
            })
          ),
          React.createElement('button', { type: 'submit', className: 'button', style: { width: '100%' } }, 'Reset Password')
        ),
        React.createElement('p', { style: { textAlign: 'center', marginTop: '10px' } },
          React.createElement(Link, { to: '/login', style: { color: '#e53935', textDecoration: 'underline' } }, 'Back to login')
        )
      )
    );
  }

  /**
   * Shared layout component.  Renders the sidebar appropriate for the
   * logged in user and a top header with logout.  Child routes are
   * nested inside the content area.
   */
  function Layout({ user, setUser, onLogout }) {
    const history = useHistory();
    const location = useLocation();

    const handleLogout = () => {
      onLogout();
      history.push('/login');
    };

    // Determine which sidebar to render
    let sidebar;
    if (user.role === 'student') {
      sidebar = React.createElement(StudentSidebar, { currentPath: location.pathname });
    } else if (user.role === 'instructor') {
      sidebar = React.createElement(InstructorSidebar, { currentPath: location.pathname });
    } else if (user.role === 'admin') {
      sidebar = React.createElement(AdminSidebar, { currentPath: location.pathname });
    }

    // If the user is a student and currently suspended, render suspension page
    if (user.role === 'student' && user.suspended_until) {
      const until = new Date(user.suspended_until);
      const now = new Date();
      if (until > now) {
        return React.createElement(SuspendedPage, { user: user });
      }
    }
    return (
      React.createElement('div', { className: 'app' },
        sidebar,
        React.createElement('div', { className: 'content' },
          React.createElement(Header, { user: user, onLogout: handleLogout }),
          React.createElement(Switch, null,
            // Student routes
            user.role === 'student' && React.createElement(Route, { exact: true, path: '/' }, React.createElement(StudentDashboard, { user: user, setUser: setUser })),
            user.role === 'student' && React.createElement(Route, { path: '/new-appointment' }, React.createElement(StudentNewAppointment, { user: user, setUser: setUser })),
            user.role === 'student' && React.createElement(Route, { path: '/rewards' }, React.createElement(StudentRewards, { user: user, setUser: setUser })),
            user.role === 'student' && React.createElement(Route, { path: '/points' }, React.createElement(StudentPoints, { user: user, setUser: setUser })),
            user.role === 'student' && React.createElement(Route, { path: '/schedule' }, React.createElement(StudentSchedule, { user: user, setUser: setUser })),
            // Student calendar view
            user.role === 'student' && React.createElement(Route, { path: '/calendar' }, React.createElement(CalendarPage, { user: user })),
            // Instructor routes
            user.role === 'instructor' && React.createElement(Route, { exact: true, path: '/' }, React.createElement(InstructorDashboard, { user: user })),
            user.role === 'instructor' && React.createElement(Route, { path: '/new-slot' }, React.createElement(InstructorNewSlot, { user: user })),
            user.role === 'instructor' && React.createElement(Route, { path: '/manage' }, React.createElement(InstructorManage, { user: user })),
            user.role === 'instructor' && React.createElement(Route, { path: '/award-points' }, React.createElement(InstructorAddPoints, { user: user })),
            // Deduct points route
            user.role === 'instructor' && React.createElement(Route, { path: '/deduct-points' }, React.createElement(InstructorDeductPoints, { user: user })),
            // Courses management route
            user.role === 'instructor' && React.createElement(Route, { path: '/courses' }, React.createElement(InstructorCourses, { user: user })),
            // Instructor calendar view
            user.role === 'instructor' && React.createElement(Route, { path: '/calendar' }, React.createElement(CalendarPage, { user: user })),
            user.role === 'instructor' && React.createElement(Route, { path: '/instructor-settings' }, React.createElement(InstructorSettings, { user: user })),
            user.role === 'admin' && React.createElement(Route, { exact: true, path: '/' }, React.createElement(AdminDashboard, { user: user })),
            user.role === 'admin' && React.createElement(Route, { path: '/add-reward' }, React.createElement(AdminAddReward, { user: user })),
            user.role === 'admin' && React.createElement(Route, { path: '/add-instructor' }, React.createElement(AdminAddInstructor, { user: user })),
            user.role === 'admin' && React.createElement(Route, { path: '/add-department' }, React.createElement(AdminAddDepartment, { user: user })),
            user.role === 'admin' && React.createElement(Route, { path: '/manage-departments' }, React.createElement(AdminManageDepartments, { user: user })),
            // Admin audit logs route
            user.role === 'admin' && React.createElement(Route, { path: '/audit-logs' }, React.createElement(AdminAuditLogs, { user: user })),
            /* Notifications page accessible to all roles */
            React.createElement(Route, { path: '/notifications' }, React.createElement(NotificationsPage, { user: user })),
            React.createElement(Route, { render: () => React.createElement('div', null, 'Page not found') })
          )
        )
      )
    );
  }

  /** Header with page title and logout link */
  /**
   * Header component displayed at the top of the content area.  It shows a
   * welcome message, a notification bell with unread count and a logout
   * button.  The bell icon navigates to the notifications page when
   * clicked.  The count of unread notifications is fetched from the
   * backend when the component mounts or when the user id changes.
   */
  function Header({ user, onLogout }) {
    const history = useHistory();
    const [unreadCount, setUnreadCount] = React.useState(0);
    // Fetch unread notifications whenever the user changes or when the
    // component mounts.  This keeps the badge count up to date.
    React.useEffect(() => {
      if (!user) return;
      fetch('/api/notifications?user_id=' + user.id + '&unread=true')
        .then(res => res.json())
        .then(data => {
          if (data.status === 'ok') {
            setUnreadCount((data.notifications || []).length);
          }
        });
    }, [user && user.id]);
    // Navigate to the notifications page
    const goToNotifications = () => {
      history.push('/notifications');
    };
    return (
      React.createElement('div', { className: 'header' },
        React.createElement('h1', null, 'Welcome, ', user.username),
        React.createElement('div', { className: 'header-actions' },
          React.createElement('div', { className: 'notif-icon', onClick: goToNotifications },
            React.createElement('i', { className: 'fa fa-bell' }),
            unreadCount > 0 && React.createElement('span', { className: 'badge' }, unreadCount)
          ),
          React.createElement('div', { className: 'logout', onClick: onLogout }, 'Logout')
        )
      )
    );
  }

  /** Student sidebar navigation */
  function StudentSidebar({ currentPath }) {
    const items = [
      { to: '/', icon: 'fa-home', label: 'Dashboard' },
      { to: '/new-appointment', icon: 'fa-calendar-plus', label: 'New Appointment' },
      { to: '/schedule', icon: 'fa-calendar', label: 'My Schedule' },
      { to: '/points', icon: 'fa-coins', label: 'Points' },
      { to: '/rewards', icon: 'fa-gift', label: 'Rewards' },
      // Calendar view showing bookings in a monthly overview
      { to: '/calendar', icon: 'fa-calendar-day', label: 'Calendar' },
      { to: '/notifications', icon: 'fa-bell', label: 'Notifications' }
    ];
    return (
      React.createElement('div', { className: 'sidebar' },
        React.createElement('h2', null, 'Student'),
        items.map(item => React.createElement(Link, {
          key: item.to,
          to: item.to,
          className: 'nav-item' + (currentPath === item.to ? ' active' : '')
        },
          React.createElement('i', { className: 'fa ' + item.icon }),
          React.createElement('span', null, item.label)
        ))
      )
    );
  }

  /** Instructor sidebar navigation */
  function InstructorSidebar({ currentPath }) {
    const items = [
      { to: '/', icon: 'fa-home', label: 'Dashboard' },
      { to: '/new-slot', icon: 'fa-plus-circle', label: 'New Slot' },
      { to: '/manage', icon: 'fa-tasks', label: 'Manage Bookings' },
      { to: '/award-points', icon: 'fa-star', label: 'Award Points' },
      // Deduct points page allows instructors to subtract points from students
      { to: '/deduct-points', icon: 'fa-minus-circle', label: 'Deduct Points' },
      // Courses management page for creating courses and managing students
      { to: '/courses', icon: 'fa-book', label: 'Courses' },
      // Calendar view showing all slots and oral exams
      { to: '/calendar', icon: 'fa-calendar-day', label: 'Calendar' },
      { to: '/instructor-settings', icon: 'fa-cog', label: 'Settings' },
      { to: '/notifications', icon: 'fa-bell', label: 'Notifications' }
    ];
    return (
      React.createElement('div', { className: 'sidebar' },
        React.createElement('h2', null, 'Instructor'),
        items.map(item => React.createElement(Link, {
          key: item.to,
          to: item.to,
          className: 'nav-item' + (currentPath === item.to ? ' active' : '')
        },
          React.createElement('i', { className: 'fa ' + item.icon }),
          React.createElement('span', null, item.label)
        ))
      )
    );
  }

  /** Admin sidebar navigation */
  function AdminSidebar({ currentPath }) {
    const items = [
      { to: '/', icon: 'fa-home', label: 'Dashboard' },
      { to: '/add-reward', icon: 'fa-gift', label: 'Add Reward' },
      { to: '/add-instructor', icon: 'fa-user-plus', label: 'Add Instructor' },
      { to: '/add-department', icon: 'fa-building', label: 'Add Department' },
      { to: '/manage-departments', icon: 'fa-sitemap', label: 'Departments' },
      { to: '/audit-logs', icon: 'fa-history', label: 'Audit Logs' },
      { to: '/notifications', icon: 'fa-bell', label: 'Notifications' }
    ];
    return (
      React.createElement('div', { className: 'sidebar' },
        React.createElement('h2', null, 'Admin'),
        items.map(item => React.createElement(Link, {
          key: item.to,
          to: item.to,
          className: 'nav-item' + (currentPath === item.to ? ' active' : '')
        },
          React.createElement('i', { className: 'fa ' + item.icon }),
          React.createElement('span', null, item.label)
        ))
      )
    );
  }

  /**
   * Admin audit logs page.  Displays a list of audit log entries recorded
   * by the backend.  Only accessible to administrators via the
   * `/audit-logs` route.  It fetches the logs using the admin's user id and
   * renders them in a simple table.  If no logs are present the page
   * indicates that to the user.
   */
  function AdminAuditLogs({ user }) {
    const [logs, setLogs] = React.useState([]);
    const [error, setError] = React.useState('');
    const [filter, setFilter] = React.useState('');
    const [loading, setLoading] = React.useState(false);

    const ACTION_COLORS = {
      login: '#1565c0',
      signup: '#2e7d32',
      change_password: '#6a1b9a',
      password_forgot: '#e65100',
      password_reset: '#e65100',
      award_points: '#1b5e20',
      deduct_points: '#b71c1c',
      reward_redeem: '#4a148c',
      reward_create: '#006064',
      reward_edit: '#006064',
      reward_delete: '#b71c1c',
      booking_create: '#0d47a1',
      booking_cancel: '#bf360c',
      slot_create: '#01579b',
      slot_edit: '#01579b',
      slot_delete: '#b71c1c',
      course_create: '#1a237e',
      course_delete: '#b71c1c',
      course_add_student: '#1b5e20',
      course_remove_student: '#bf360c',
      attendance_mark_attended: '#2e7d32',
      attendance_mark_no_show: '#c62828',
      department_create: '#37474f',
      set_department: '#37474f',
      set_no_show_limit: '#4e342e',
      instructor_deactivate: '#e65100',
      instructor_activate: '#2e7d32',
      instructor_delete: '#b71c1c',
      instructor_edit: '#0277bd',
    };

    const loadLogs = () => {
      setLoading(true);
      setError('');
      fetch('/api/audit_logs?admin_id=' + user.id)
        .then(res => res.json())
        .then(data => {
          setLoading(false);
          if (data.status === 'ok') {
            setLogs(data.logs || []);
          } else {
            setError(data.message || 'Failed to load logs');
          }
        })
        .catch(() => { setLoading(false); setError('Failed to load logs'); });
    };

    // Load audit logs on mount
    React.useEffect(() => { loadLogs(); }, [user.id]);

    const filteredLogs = filter
      ? logs.filter(log =>
          (log.username || '').toLowerCase().includes(filter.toLowerCase()) ||
          (log.action || '').toLowerCase().includes(filter.toLowerCase()) ||
          (log.details || '').toLowerCase().includes(filter.toLowerCase())
        )
      : logs;

    return (
      React.createElement('div', null,
        React.createElement('div', { style: { display: 'flex', alignItems: 'center', justifyContent: 'space-between', marginBottom: '12px' } },
          React.createElement('h2', { style: { margin: 0 } }, 'Audit Logs'),
          React.createElement('button', {
            onClick: loadLogs,
            className: 'button',
            style: { padding: '6px 16px', fontSize: '13px' },
            disabled: loading
          }, loading ? 'Loading...' : '↻ Refresh')
        ),
        React.createElement('input', {
          type: 'text',
          placeholder: 'Filter by user, action, or details...',
          value: filter,
          onChange: e => setFilter(e.target.value),
          style: { width: '100%', padding: '8px', marginBottom: '12px', boxSizing: 'border-box', border: '1px solid #ccc', borderRadius: '4px', fontSize: '13px' }
        }),
        error && React.createElement('div', { className: 'message error' }, error),
        filteredLogs.length === 0 && !error
          ? React.createElement('p', null, loading ? 'Loading...' : 'No audit logs.')
          : React.createElement('table', { className: 'table' },
            React.createElement('thead', null,
              React.createElement('tr', null,
                React.createElement('th', null, '#'),
                React.createElement('th', null, 'User'),
                React.createElement('th', null, 'Action'),
                React.createElement('th', null, 'Details'),
                React.createElement('th', null, 'Timestamp')
              )
            ),
            React.createElement('tbody', null,
              filteredLogs.map(log =>
                React.createElement('tr', { key: log.id },
                  React.createElement('td', { style: { color: '#999', fontSize: '12px' } }, log.id),
                  React.createElement('td', { style: { fontWeight: 600 } }, log.username || log.user_id),
                  React.createElement('td', null,
                    React.createElement('span', {
                      style: {
                        background: ACTION_COLORS[log.action] || '#555',
                        color: '#fff',
                        padding: '2px 8px',
                        borderRadius: '12px',
                        fontSize: '12px',
                        whiteSpace: 'nowrap'
                      }
                    }, log.action)
                  ),
                  React.createElement('td', null, log.details),
                  React.createElement('td', { style: { whiteSpace: 'nowrap', fontSize: '12px', color: '#555' } }, new Date(log.timestamp).toLocaleString())
                )
              )
            )
          )
      )
    );
  }

  /** Student dashboard view */
  function StudentDashboard({ user, setUser }) {
    const [bookings, setBookings] = React.useState([]);
    const [points, setPoints] = React.useState(user.points);
    const [transactions, setTransactions] = React.useState([]);
    const [message, setMessage] = React.useState('');
    const [error, setError] = React.useState('');

    // Fetch bookings and points on mount
    React.useEffect(() => {
      // Load bookings
      fetch('/api/bookings?user_id=' + user.id)
        .then(res => res.json())
        .then(data => {
          if (data.status === 'ok') {
            setBookings(data.bookings);
          }
        });
      // Load points and transactions
      fetch('/api/points?user_id=' + user.id)
        .then(res => res.json())
        .then(data => {
          if (data.status === 'ok') {
            setPoints(data.points);
            setTransactions(data.transactions || []);
            // Update user points in parent state and local storage
            const updatedUser = { ...user, points: data.points };
            window.localStorage.setItem('user', JSON.stringify(updatedUser));
            setUser(updatedUser);
          }
        });
    }, []);

    // Cancel a booking and update state
    const cancelBooking = (id) => {
      const reason = prompt('Reason for cancelling this booking? (optional)', '');
      if (reason === null) return;
      fetch('/api/cancel_booking', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ user_id: user.id, booking_id: id, reason })
      })
        .then(res => res.json())
        .then(data => {
          if (data.status === 'ok') {
            setMessage('Booking cancelled');
            setBookings(bookings.map(b => b.id === id ? { ...b, status: 'cancelled' } : b));
          } else {
            setError(data.message || 'Unable to cancel');
          }
        });
    };

    // Build rows for the points transactions table
    const pointRows = transactions
      .slice(-5)
      .reverse()
      .map((t, idx) =>
        React.createElement(
          'tr',
          { key: idx },
          React.createElement('td', null, new Date(t.timestamp).toLocaleDateString()),
          React.createElement('td', null, t.description),
          React.createElement('td', null, (t.type === 'debit' ? '-' : '+') + t.amount)
        )
      );

    // Build rows for upcoming bookings
    const bookingRows = bookings.length === 0
      ? [
          React.createElement(
            'tr',
            { key: 'empty' },
            React.createElement('td', { colSpan: 5 }, 'No bookings yet')
          )
        ]
      : bookings.map(b => {
          const slot = b.slot || {};
          const status = b.status;
          return React.createElement(
            'tr',
            { key: b.id },
            // Date
            React.createElement('td', null, slot.date),
            // Time
            React.createElement('td', null, slot.start_time + ' - ' + slot.end_time),
            // Instructor name (prefer explicit name or username, fallback to ID)
            React.createElement(
              'td',
              null,
              slot.instructor_name ||
                (slot.instructor && slot.instructor.username) ||
                ('Instructor ' + (slot.instructor_id || ''))
            ),
            // Status
            React.createElement('td', null, status),
            // Cancel button only if status is booked
            React.createElement(
              'td',
              null,
              status === 'booked'
                ? React.createElement(
                    'button',
                    { className: 'button', onClick: () => cancelBooking(b.id) },
                    'Cancel'
                  )
                : null
            )
          );
        });

    // Compute points earned and used for display
    const earned = transactions.reduce(
      (sum, t) => sum + (t.type === 'credit' ? t.amount : 0),
      0
    );
    const used = transactions.reduce(
      (sum, t) => sum + (t.type === 'debit' ? t.amount : 0),
      0
    );

    // Compose the dashboard layout with summary statistics and tables
    return React.createElement(
      'div',
      null,
      React.createElement('h2', null, 'Student Dashboard'),
      message && React.createElement('div', { className: 'message' }, message),
      error && React.createElement('div', { className: 'message error' }, error),
      // Stats summary cards
      React.createElement(
        'div',
        { className: 'stats-grid' },
        React.createElement(
          'div',
          { className: 'stat-card' },
          React.createElement('h4', null, 'Points Balance'),
          React.createElement('p', null, points)
        ),
        React.createElement(
          'div',
          { className: 'stat-card' },
          React.createElement('h4', null, 'Points Earned'),
          React.createElement('p', null, earned)
        ),
        React.createElement(
          'div',
          { className: 'stat-card' },
          React.createElement('h4', null, 'Points Used'),
          React.createElement('p', null, used)
        )
      ),
      // Card for recent transactions
      React.createElement(
        'div',
        { className: 'card' },
        React.createElement('h3', null, 'Recent Transactions'),
        React.createElement(
          'table',
          null,
          React.createElement(
            'thead',
            null,
            React.createElement(
              'tr',
              null,
              React.createElement('th', null, 'Date'),
              React.createElement('th', null, 'Description'),
              React.createElement('th', null, 'Amount')
            )
          ),
          React.createElement('tbody', null, pointRows)
        )
      ),
      // Card for bookings
      React.createElement(
        'div',
        { className: 'card' },
        React.createElement('h3', null, 'Upcoming Bookings'),
        React.createElement(
          'table',
          null,
          React.createElement(
            'thead',
            null,
            React.createElement(
              'tr',
              null,
              React.createElement('th', null, 'Date'),
              React.createElement('th', null, 'Time'),
              React.createElement('th', null, 'Instructor'),
              React.createElement('th', null, 'Status'),
              React.createElement('th', null, 'Actions')
            )
          ),
          React.createElement('tbody', null, bookingRows)
        )
      )
    );
  }

  /** New appointment booking page */
  function StudentNewAppointment({ user, setUser }) {
    const [slots, setSlots] = React.useState([]);
    const [departments, setDepartments] = React.useState([]);
    const [filterDept, setFilterDept] = React.useState('');
    const [message, setMessage] = React.useState('');
    const [error, setError] = React.useState('');
    // Fetch departments and initial slots on mount
    React.useEffect(() => {
      fetch('/api/departments')
        .then(res => res.json())
        .then(data => {
          if (data.status === 'ok') setDepartments(data.departments);
        });
      loadSlots(filterDept);
    }, []);
    // Reload slots when department filter changes
    React.useEffect(() => {
      loadSlots(filterDept);
    }, [filterDept]);

    const loadSlots = (dept) => {
      // Always restrict slots to those available for this student
      const base = '/api/slots?student_id=' + user.id;
      const url = dept ? base + '&department_id=' + dept : base;
      fetch(url)
        .then(res => res.json())
        .then(data => {
          if (data.status === 'ok') setSlots(data.slots);
        });
    };

    // Book a slot and update state accordingly
    const book = (slotId) => {
      setMessage('');
      setError('');
      fetch('/api/bookings', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ user_id: user.id, slot_id: slotId })
      })
        .then(res => res.json())
        .then(data => {
          if (data.status === 'ok') {
            setMessage('Booking successful');
            // decrement remaining count locally
            setSlots(slots.map(s => (s.id === slotId ? { ...s, remaining: s.remaining - 1 } : s)));
          } else {
            setError(data.message || 'Booking failed');
          }
        });
    };

    // Build rows for the slots table
    const slotRows =
      slots.length === 0
        ? [
            // When no slots are available, span across all columns including Instructor
            React.createElement(
              'tr',
              { key: 'empty' },
              React.createElement('td', { colSpan: 6 }, 'No slots available')
            )
          ]
        : slots.map(slot => {
            // Determine instructor display string
            const instructorDisplay =
              slot.instructor_name ||
              (slot.instructor && slot.instructor.username) ||
              'Instructor ' + (slot.instructor_id || '');
            return React.createElement(
              'tr',
              { key: slot.id },
              // Date column
              React.createElement('td', null, slot.date),
              // Instructor name column directly after date
              React.createElement('td', null, instructorDisplay),
              // Time column showing start and end
              React.createElement('td', null, slot.start_time + ' - ' + slot.end_time),
              // Type of slot
              React.createElement('td', null, slot.type),
              // Remaining seats or Full
              React.createElement('td', null, slot.remaining > 0 ? slot.remaining : 'Full'),
              // Action button cell
              React.createElement(
                'td',
                null,
                React.createElement(
                  'button',
                  {
                    className: 'button',
                    onClick: () => book(slot.id),
                    disabled: slot.remaining <= 0
                  },
                  'Book'
                )
              )
            );
          });

    // Compose the new appointment page
    return React.createElement(
      'div',
      null,
      React.createElement('h2', null, 'New Appointment'),
      message && React.createElement('div', { className: 'message' }, message),
      error && React.createElement('div', { className: 'message error' }, error),
      // Department filter
      React.createElement('div', { className: 'form-group' },
        React.createElement('label', null, 'Filter by Department'),
        React.createElement('select', { value: filterDept, onChange: e => setFilterDept(e.target.value) },
          React.createElement('option', { value: '' }, 'All'),
          departments.map(d => React.createElement('option', { key: d.id, value: d.id }, d.name))
        )
      ),
      React.createElement(
        'div',
        { className: 'card' },
        React.createElement('h3', null, 'Available Slots'),
        React.createElement(
          'table',
          null,
          React.createElement(
            'thead',
            null,
            React.createElement(
              'tr',
              null,
              // Date header
              React.createElement('th', null, 'Date'),
              // Instructor header directly after date
              React.createElement('th', null, 'Instructor'),
              // Time header
              React.createElement('th', null, 'Time'),
              // Type header
              React.createElement('th', null, 'Type'),
              // Remaining header
              React.createElement('th', null, 'Remaining'),
              // Empty header for action button
              React.createElement('th', null, '')
            )
          ),
          React.createElement('tbody', null, slotRows)
        )
      )
    );
  }

  /** Rewards catalog page */
  function StudentRewards({ user, setUser }) {
    const [rewards, setRewards] = React.useState([]);
    const [message, setMessage] = React.useState('');
    const [error, setError] = React.useState('');
    // Always parse points as integer to avoid string/number comparison bugs
    const [points, setPoints] = React.useState(parseInt(user.points, 10) || 0);
    // Load rewards AND fetch fresh points balance from server on mount
    React.useEffect(() => {
      fetch('/api/rewards')
        .then(res => res.json())
        .then(data => {
          if (data.status === 'ok') setRewards(data.rewards);
        });
      // Fetch fresh points from server to ensure accuracy
      fetch('/api/points?user_id=' + user.id)
        .then(res => res.json())
        .then(data => {
          if (data.status === 'ok') {
            const freshPoints = parseInt(data.points, 10) || 0;
            setPoints(freshPoints);
            const updatedUser = { ...user, points: freshPoints };
            window.localStorage.setItem('user', JSON.stringify(updatedUser));
            setUser(updatedUser);
          }
        });
    }, []);
    const [popup, setPopup] = React.useState(null); // { name, code, cost }

    // Redeem a reward and show popup with code
    const redeem = (reward) => {
      setMessage('');
      setError('');
      fetch('/api/redeem', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ user_id: user.id, reward_id: reward.id })
      })
        .then(res => res.json())
        .then(data => {
          if (data.status === 'ok') {
            const newPoints = parseInt(data.points, 10) || 0;
            setPoints(newPoints);
            const updatedUser = { ...user, points: newPoints };
            window.localStorage.setItem('user', JSON.stringify(updatedUser));
            setUser(updatedUser);
            // Show popup with redemption code
            setPopup({ name: reward.name, code: data.code, cost: reward.cost });
          } else {
            setError(data.message || 'Unable to redeem');
          }
        })
        .catch(() => setError('Network error. Please try again.'));
    };

    // Build reward cards for catalog; show a simple message if none are available
    const rewardCards =
      rewards.length === 0
        ? [
            React.createElement(
              'p',
              { key: 'empty' },
              'No rewards available'
            )
          ]
        : rewards.map((reward) =>
            React.createElement(
              'div',
              { className: 'reward-card', key: reward.id },
              // icon
              React.createElement('i', { className: 'fa fa-gift' }),
              // reward name
              React.createElement('h4', null, reward.name),
              // reward description
              React.createElement('p', null, reward.description),
              // cost and redeem button
              React.createElement(
                'div',
                { className: 'reward-info' },
                React.createElement(
                  'span',
                  { className: 'reward-cost' },
                  reward.cost + ' pts'
                ),
                React.createElement(
                  'button',
                  {
                    className: 'button',
                    onClick: () => redeem(reward),
                    // Disable the button only when the student does not have
                    // enough points for the reward.  Use Number() to ensure
                    // both values are numeric.  Without this conversion a
                    // string comparison could give incorrect results (e.g.
                    // '600' < '1500' is false lexicographically).  We
                    // deliberately use < rather than <= so that students
                    // can redeem when points equal the cost.
                    disabled: Number(points) < Number(reward.cost)
                  },
                  'Redeem'
                )
              )
            )
          );

    // Compose the rewards catalog page with card grid
    return React.createElement(
      'div',
      null,
      // Redemption code popup overlay
      popup && React.createElement(
        'div',
        {
          style: {
            position: 'fixed', top: 0, left: 0, right: 0, bottom: 0,
            background: 'rgba(0,0,0,0.55)', zIndex: 1000,
            display: 'flex', alignItems: 'center', justifyContent: 'center'
          },
          onClick: () => setPopup(null)
        },
        React.createElement(
          'div',
          {
            style: {
              background: '#fff', borderRadius: '12px', padding: '36px 40px',
              maxWidth: '400px', width: '90%', textAlign: 'center',
              boxShadow: '0 8px 32px rgba(0,0,0,0.25)'
            },
            onClick: e => e.stopPropagation()
          },
          React.createElement('div', { style: { fontSize: '48px', marginBottom: '8px' } }, '🎁'),
          React.createElement('h3', { style: { margin: '0 0 6px', color: '#b71c1c' } }, 'Reward Redeemed!'),
          React.createElement('p', { style: { color: '#555', marginBottom: '20px' } },
            'You successfully redeemed: ', React.createElement('strong', null, popup.name),
            ' (', popup.cost, ' pts)'
          ),
          React.createElement('div', {
            style: {
              background: '#f5f5f5', border: '2px dashed #b71c1c', borderRadius: '8px',
              padding: '16px', marginBottom: '20px'
            }
          },
            React.createElement('p', { style: { margin: '0 0 6px', fontSize: '12px', color: '#999', textTransform: 'uppercase', letterSpacing: '1px' } }, 'Your Redemption Code'),
            React.createElement('div', { style: { fontSize: '24px', fontWeight: 'bold', letterSpacing: '4px', color: '#b71c1c', fontFamily: 'monospace' } }, popup.code)
          ),
          React.createElement('p', { style: { fontSize: '12px', color: '#999', marginBottom: '20px' } },
            'Save this code — it will not be shown again.'
          ),
          React.createElement(
            'button',
            { className: 'button', onClick: () => setPopup(null), style: { width: '100%' } },
            'Close'
          )
        )
      ),
      React.createElement('h2', null, 'Rewards Catalog'),
      error && React.createElement('div', { className: 'message error' }, error),
      React.createElement(
        'p',
        null,
        React.createElement('strong', null, 'Your Points: '),
        points
      ),
      React.createElement(
        'div',
        { className: 'rewards-grid' },
        rewardCards
      )
    );
  }

  /** Student schedule page (shows all bookings) */
  function StudentSchedule({ user }) {
    const [bookings, setBookings] = React.useState([]);
    // Load bookings on mount
    React.useEffect(() => {
      fetch('/api/bookings?user_id=' + user.id)
        .then(res => res.json())
        .then(data => {
          if (data.status === 'ok') setBookings(data.bookings);
        });
    }, []);

    // Build rows for the schedule table
    const scheduleRows =
      bookings.length === 0
        ? [
            React.createElement(
              'tr',
              { key: 'empty' },
              // span across all columns (Date, Time, Type, Instructor, Status)
              React.createElement('td', { colSpan: 5 }, 'No bookings yet')
            )
          ]
        : bookings.map(b => {
            const slot = b.slot || {};
            return React.createElement(
              'tr',
              { key: b.id },
              // Date
              React.createElement('td', null, slot.date),
              // Time
              React.createElement('td', null, slot.start_time + ' - ' + slot.end_time),
              // Type
              React.createElement('td', null, slot.type),
              // Instructor name
              React.createElement(
                'td',
                null,
                slot.instructor_name ||
                  (slot.instructor && slot.instructor.username) ||
                  ('Instructor ' + (slot.instructor_id || ''))
              ),
              // Status
              React.createElement('td', null, b.status)
            );
          });

    // Compose the student schedule page
    return React.createElement(
      'div',
      null,
      React.createElement('h2', null, 'My Schedule'),
      React.createElement(
        'div',
        { className: 'card' },
        React.createElement(
          'table',
          null,
          React.createElement(
            'thead',
            null,
            React.createElement(
              'tr',
              null,
              React.createElement('th', null, 'Date'),
              React.createElement('th', null, 'Time'),
              React.createElement('th', null, 'Type'),
              React.createElement('th', null, 'Instructor'),
              React.createElement('th', null, 'Status')
            )
          ),
          React.createElement('tbody', null, scheduleRows)
        )
      )
    );
  }

  /** Points detail page for students */
  function StudentPoints({ user, setUser }) {
    const [points, setPoints] = React.useState(user.points);
    const [transactions, setTransactions] = React.useState([]);
    // Load points and transactions on mount
    React.useEffect(() => {
      fetch('/api/points?user_id=' + user.id)
        .then(res => res.json())
        .then(data => {
          if (data.status === 'ok') {
            setPoints(data.points);
            setTransactions(data.transactions || []);
            // update parent user state
            const updatedUser = { ...user, points: data.points };
            window.localStorage.setItem('user', JSON.stringify(updatedUser));
            setUser(updatedUser);
          }
        });
    }, []);

    // Build rows for the transaction history
    const transactionRows =
      transactions.length === 0
        ? [
            React.createElement(
              'tr',
              { key: 'empty' },
              React.createElement('td', { colSpan: 3 }, 'No transactions')
            )
          ]
        : transactions
            .slice()
            .reverse()
            .map((t, idx) =>
              React.createElement(
                'tr',
                { key: idx },
                React.createElement('td', null, new Date(t.timestamp).toLocaleDateString()),
                React.createElement('td', null, t.description),
                React.createElement(
                  'td',
                  null,
                  (t.type === 'debit' ? '-' : '+') + t.amount
                )
              )
            );

    // Compose the points detail page
    return React.createElement(
      'div',
      null,
      React.createElement('h2', null, 'Points'),
      React.createElement(
        'p',
        null,
        React.createElement('strong', null, 'Your total points: '),
        points
      ),
      React.createElement(
        'div',
        { className: 'card' },
        React.createElement('h3', null, 'Transaction History'),
        React.createElement(
          'table',
          null,
          React.createElement(
            'thead',
            null,
            React.createElement(
              'tr',
              null,
              React.createElement('th', null, 'Date'),
              React.createElement('th', null, 'Description'),
              React.createElement('th', null, 'Amount')
            )
          ),
          React.createElement('tbody', null, transactionRows)
        )
      )
    );
  }

  /** Instructor dashboard page showing slots and bookings summary */
  function InstructorDashboard({ user }) {
    const [slots, setSlots] = React.useState([]);
    // Load slots on mount
    React.useEffect(() => {
      fetch('/api/slots?instructor_id=' + user.id)
        .then(res => res.json())
        .then(data => {
          if (data.status === 'ok') setSlots(data.slots);
        });
    }, []);

    // Build rows for instructor's slots table
    const slotRows =
      slots.length === 0
        ? [
            React.createElement(
              'tr',
              { key: 'empty' },
              React.createElement('td', { colSpan: 5 }, 'No slots yet')
            )
          ]
        : slots.map(slot =>
            React.createElement(
              'tr',
              { key: slot.id },
              React.createElement('td', null, slot.date),
              React.createElement('td', null, slot.start_time + ' - ' + slot.end_time),
              React.createElement('td', null, slot.type),
              React.createElement('td', null, slot.remaining),
              React.createElement(
                'td',
                null,
                React.createElement(Link, { to: '/manage?slot=' + slot.id, className: 'button' }, 'Manage')
              )
            )
          );

    // Compose the instructor dashboard page
    return React.createElement(
      'div',
      null,
      React.createElement('h2', null, 'Instructor Dashboard'),
      React.createElement(
        'div',
        { className: 'card' },
        React.createElement('h3', null, 'Your Slots'),
        React.createElement(
          'table',
          null,
          React.createElement(
            'thead',
            null,
            React.createElement(
              'tr',
              null,
              React.createElement('th', null, 'Date'),
              React.createElement('th', null, 'Time'),
              React.createElement('th', null, 'Type'),
              React.createElement('th', null, 'Remaining'),
              React.createElement('th', null, '')
            )
          ),
          React.createElement('tbody', null, slotRows)
        )
      )
    );
  }

  /** Instructor create new slot page */
  function InstructorNewSlot({ user }) {
    const [date, setDate] = React.useState('');
    const [startTime, setStartTime] = React.useState('');
    const [endTime, setEndTime] = React.useState('');
    const [capacity, setCapacity] = React.useState(1);
    const [type, setType] = React.useState('Office Hours');
    const [message, setMessage] = React.useState('');
    const [error, setError] = React.useState('');
    // Handle form submission to create a new slot
    const handleSubmit = (e) => {
      e.preventDefault();
      setMessage('');
      setError('');
      fetch('/api/slots', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({
          instructor_id: user.id,
          date: date,
          start_time: startTime,
          end_time: endTime,
          capacity: parseInt(capacity),
          type: type
        })
      })
        .then(res => res.json())
        .then(data => {
          if (data.status === 'ok') {
            setMessage('Slot created successfully');
            // reset form fields
            setDate('');
            setStartTime('');
            setEndTime('');
            setCapacity(1);
          } else {
            setError(data.message || 'Failed to create slot');
          }
        });
    };

    // Compose the new slot creation form
    return React.createElement(
      'div',
      null,
      React.createElement('h2', null, 'Create New Slot'),
      message && React.createElement('div', { className: 'message' }, message),
      error && React.createElement('div', { className: 'message error' }, error),
      React.createElement(
        'form',
        { onSubmit: handleSubmit, className: 'card' },
        React.createElement(
          'div',
          { className: 'form-group' },
          React.createElement('label', null, 'Date'),
          React.createElement('input', {
            type: 'date',
            value: date,
            onChange: e => setDate(e.target.value),
            required: true
          })
        ),
        React.createElement(
          'div',
          { className: 'form-group' },
          React.createElement('label', null, 'Start Time'),
          React.createElement('input', {
            type: 'time',
            value: startTime,
            onChange: e => setStartTime(e.target.value),
            required: true
          })
        ),
        React.createElement(
          'div',
          { className: 'form-group' },
          React.createElement('label', null, 'End Time'),
          React.createElement('input', {
            type: 'time',
            value: endTime,
            onChange: e => setEndTime(e.target.value),
            required: true
          })
        ),
        React.createElement(
          'div',
          { className: 'form-group' },
          React.createElement('label', null, 'Capacity'),
          React.createElement('input', {
            type: 'number',
            min: 1,
            value: capacity,
            onChange: e => setCapacity(e.target.value),
            required: true
          })
        ),
        React.createElement(
          'div',
          { className: 'form-group' },
          React.createElement('label', null, 'Type'),
          React.createElement(
            'select',
            { value: type, onChange: e => setType(e.target.value) },
            React.createElement('option', { value: 'Office Hours' }, 'Office Hours'),
            React.createElement('option', { value: 'Oral Defense' }, 'Oral Defense')
          )
        ),
        React.createElement('button', { type: 'submit', className: 'button' }, 'Create Slot')
      )
    );
  }

  /** Instructor manage bookings page */
  function InstructorManage({ user }) {
    const [bookings, setBookings] = React.useState([]);
    const [message, setMessage] = React.useState('');
    const [error, setError] = React.useState('');
    // slot filter from query param
    const location = useLocation();
    const params = new URLSearchParams(location.search);
    const slotFilter = params.get('slot');
    // Load bookings whenever slotFilter changes
    React.useEffect(() => {
      fetch('/api/bookings?instructor_id=' + user.id)
        .then(res => res.json())
        .then(data => {
          if (data.status === 'ok') {
            let bks = data.bookings;
            if (slotFilter) {
              bks = bks.filter(b => String(b.slot.id) === slotFilter);
            }
            setBookings(bks);
          }
        });
    }, [slotFilter]);

    // Mark attendance for a booking
    const markAttendance = (bookingId, attended) => {
      setMessage('');
      setError('');
      fetch('/api/attendance', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ instructor_id: user.id, booking_id: bookingId, attended: attended })
      })
        .then(res => res.json())
        .then(data => {
          if (data.status === 'ok') {
            setMessage('Attendance recorded');
            setBookings(
              bookings.map(b =>
                b.id === bookingId ? { ...b, status: attended ? 'attended' : 'no-show' } : b
              )
            );
          } else {
            setError(data.message || 'Failed to record attendance');
          }
        });
    };

    // Build rows for bookings table
    const bookingRows =
      bookings.length === 0
        ? [
            React.createElement(
              'tr',
              { key: 'empty' },
              React.createElement('td', { colSpan: 5 }, 'No bookings')
            )
          ]
        : bookings.map(b => {
            const slot = b.slot;
            const student = b.student;
            return React.createElement(
              'tr',
              { key: b.id },
              React.createElement('td', null, student ? student.username : ''),
              React.createElement('td', null, slot.date),
              React.createElement('td', null, slot.start_time + ' - ' + slot.end_time),
              React.createElement('td', null, b.status),
              React.createElement(
                'td',
                null,
                b.status === 'booked'
                  ? React.createElement(
                      'span',
                      null,
                      React.createElement(
                        'button',
                        { className: 'button', onClick: () => markAttendance(b.id, true) },
                        'Attended'
                      ),
                      React.createElement(
                        'button',
                        {
                          className: 'button',
                          style: { marginLeft: '6px' },
                          onClick: () => markAttendance(b.id, false)
                        },
                        'No‑Show'
                      )
                    )
                  : null
              )
            );
          });

    // Compose the manage bookings page
    return React.createElement(
      'div',
      null,
      React.createElement('h2', null, 'Manage Bookings'),
      message && React.createElement('div', { className: 'message' }, message),
      error && React.createElement('div', { className: 'message error' }, error),
      React.createElement(
        'div',
        { className: 'card' },
        React.createElement(
          'table',
          null,
          React.createElement(
            'thead',
            null,
            React.createElement(
              'tr',
              null,
              React.createElement('th', null, 'Student'),
              React.createElement('th', null, 'Date'),
              React.createElement('th', null, 'Time'),
              React.createElement('th', null, 'Status'),
              React.createElement('th', null, '')
            )
          ),
          React.createElement('tbody', null, bookingRows)
        )
      )
    );
  }

  /** Instructor award points page */
  function InstructorAddPoints({ user }) {
    const [students, setStudents] = React.useState([]);
    const [message, setMessage] = React.useState('');
    const [error, setError] = React.useState('');
    React.useEffect(() => {
      fetch('/api/users?role=student')
        .then(res => res.json())
        .then(data => {
          if (data.status === 'ok') setStudents(data.users);
        });
    }, []);
    const award = (studentId) => {
      const pts = parseInt(prompt('Enter points to award:', '10'), 10);
      if (!pts || isNaN(pts) || pts <= 0) return;
      fetch('/api/award_points', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ instructor_id: user.id, student_id: studentId, points: pts, description: 'Awarded by instructor' })
      })
        .then(res => res.json())
        .then(data => {
          if (data.status === 'ok') {
            setMessage('Points awarded');
            setError('');
            // update local list points
            setStudents(students.map(s => s.id === studentId ? { ...s, points: data.points } : s));
          } else {
            setError(data.message || 'Failed to award');
          }
        });
    };
    const rows = students.length === 0 ? [
      React.createElement('tr', { key: 'empty' }, React.createElement('td', { colSpan: 4 }, 'No students found'))
    ] : students.map(s => React.createElement('tr', { key: s.id },
      React.createElement('td', null, s.username),
      React.createElement('td', null, s.points),
      React.createElement('td', null, s.department_id || ''),
      React.createElement('td', null,
        React.createElement('button', { className: 'button', onClick: () => award(s.id) }, 'Award')
      )
    ));
    return React.createElement('div', null,
      React.createElement('h2', null, 'Award Points'),
      message && React.createElement('div', { className: 'message' }, message),
      error && React.createElement('div', { className: 'message error' }, error),
      React.createElement('div', { className: 'card' },
        React.createElement('h3', null, 'Students'),
        React.createElement('table', null,
          React.createElement('thead', null,
            React.createElement('tr', null,
              React.createElement('th', null, 'Student'),
              React.createElement('th', null, 'Points'),
              React.createElement('th', null, 'Dept'),
              React.createElement('th', null, '')
            )
          ),
          React.createElement('tbody', null, rows)
        )
      )
    );
  }

  /** Instructor settings page to adjust no‑show threshold */
  function InstructorSettings({ user }) {
    const [limit, setLimit] = React.useState(user.no_show_limit || 3);
    const [message, setMessage] = React.useState('');
    const [error, setError] = React.useState('');
    const save = () => {
      const val = parseInt(limit, 10);
      if (!val || isNaN(val) || val < 1) {
        setError('Limit must be a positive integer');
        return;
      }
      fetch('/api/set_no_show_limit', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ instructor_id: user.id, limit: val })
      })
        .then(res => res.json())
        .then(data => {
          if (data.status === 'ok') {
            setMessage('Updated successfully');
            setError('');
          } else {
            setError(data.message || 'Failed to update');
          }
        })
        .catch(() => setError('Failed to update'));
    };
    return React.createElement('div', null,
      React.createElement('h2', null, 'Instructor Settings'),
      message && React.createElement('div', { className: 'message' }, message),
      error && React.createElement('div', { className: 'message error' }, error),
      React.createElement('div', { className: 'card' },
        React.createElement('h3', null, 'No‑Show Suspension Threshold'),
        React.createElement('p', null, 'Number of absences after which a student will be suspended'),
        React.createElement('input', { type: 'number', min: 1, value: limit, onChange: e => setLimit(e.target.value) }),
        React.createElement('button', { className: 'button', onClick: save, style: { marginTop: '10px' } }, 'Save')
      )
    );
  }

  /** Admin add instructor page */
  function AdminAddInstructor({ user }) {
    const [username, setUsername] = React.useState('');
    // No password inputs for new instructor; default password will be assigned and instructor must change it
    const [departmentId, setDepartmentId] = React.useState('');
    const [departments, setDepartments] = React.useState([]);
    const [message, setMessage] = React.useState('');
    const [error, setError] = React.useState('');
    React.useEffect(() => {
      fetch('/api/departments')
        .then(res => res.json())
        .then(data => {
          if (data.status === 'ok') setDepartments(data.departments);
        });
    }, []);
    const handleSubmit = (e) => {
      e.preventDefault();
      setMessage('');
      setError('');
      fetch('/api/add_instructor', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ admin_id: user.id, username: username.trim(), department_id: departmentId || null })
      })
        .then(res => res.json())
        .then(data => {
          if (data.status === 'ok') {
            setMessage('Instructor added successfully (default password is P@ssw0rd)');
            setUsername('');
          } else {
            setError(data.message || 'Failed to add instructor');
          }
        })
        .catch(() => setError('Failed to add instructor'));
    };
    return React.createElement('div', null,
      React.createElement('h2', null, 'Add Instructor'),
      message && React.createElement('div', { className: 'message' }, message),
      error && React.createElement('div', { className: 'message error' }, error),
      React.createElement('form', { onSubmit: handleSubmit, className: 'card' },
        React.createElement('div', { className: 'form-group' },
          React.createElement('label', null, 'Username'),
          React.createElement('input', { type: 'text', value: username, onChange: e => setUsername(e.target.value), required: true })
        ),
        React.createElement('div', { className: 'form-group' },
          React.createElement('label', null, 'Department (optional)'),
          React.createElement('select', { value: departmentId, onChange: e => setDepartmentId(e.target.value) },
            React.createElement('option', { value: '' }, 'Select department'),
            departments.map(dept => React.createElement('option', { key: dept.id, value: dept.id }, dept.name))
          )
        ),
        React.createElement('p', { style: { fontSize: '0.9rem', color: '#555', margin: '8px 0' } }, 'Default password for new instructors is P@ssw0rd (they will be prompted to change it).'),
        React.createElement('button', { type: 'submit', className: 'button' }, 'Add Instructor')
      )
    );
  }

  /** Admin add department page */
  function AdminAddDepartment({ user }) {
    const [name, setName] = React.useState('');
    const [message, setMessage] = React.useState('');
    const [error, setError] = React.useState('');
    const handleSubmit = (e) => {
      e.preventDefault();
      setMessage('');
      setError('');
      fetch('/api/add_department', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ admin_id: user.id, name: name.trim() })
      })
        .then(res => res.json())
        .then(data => {
          if (data.status === 'ok') {
            setMessage('Department added successfully');
            setName('');
          } else {
            setError(data.message || 'Failed to add department');
          }
        })
        .catch(() => setError('Failed to add department'));
    };
    return React.createElement('div', null,
      React.createElement('h2', null, 'Add Department'),
      message && React.createElement('div', { className: 'message' }, message),
      error && React.createElement('div', { className: 'message error' }, error),
      React.createElement('form', { onSubmit: handleSubmit, className: 'card' },
        React.createElement('div', { className: 'form-group' },
          React.createElement('label', null, 'Department Name'),
          React.createElement('input', { type: 'text', value: name, onChange: e => setName(e.target.value), required: true })
        ),
        React.createElement('button', { type: 'submit', className: 'button' }, 'Add Department')
      )
    );
  }

  /** Admin manage departments page (assign instructors to departments) */
  function AdminManageDepartments({ user }) {
    const [instructors, setInstructors] = React.useState([]);
    const [departments, setDepartments] = React.useState([]);
    const [message, setMessage] = React.useState('');
    const [error, setError] = React.useState('');
    React.useEffect(() => {
      fetch('/api/users?role=instructor')
        .then(res => res.json())
        .then(data => {
          if (data.status === 'ok') setInstructors(data.users);
        });
      fetch('/api/departments')
        .then(res => res.json())
        .then(data => {
          if (data.status === 'ok') setDepartments(data.departments);
        });
    }, []);
    const assign = (instrId, deptId) => {
      fetch('/api/set_department', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ admin_id: user.id, user_id: instrId, department_id: deptId })
      })
        .then(res => res.json())
        .then(data => {
          if (data.status === 'ok') {
            setMessage('Updated');
            setError('');
            setInstructors(instructors.map(i => i.id === instrId ? { ...i, department_id: deptId } : i));
          } else {
            setError(data.message || 'Failed');
          }
        });
    };
    const rows = instructors.length === 0 ? [
      React.createElement('tr', { key: 'empty' }, React.createElement('td', { colSpan: 3 }, 'No instructors'))
    ] : instructors.map(instr => React.createElement('tr', { key: instr.id },
      React.createElement('td', null, instr.username),
      React.createElement('td', null,
        React.createElement('select', { value: instr.department_id || '', onChange: e => assign(instr.id, e.target.value) },
          React.createElement('option', { value: '' }, 'None'),
          departments.map(d => React.createElement('option', { key: d.id, value: d.id }, d.name))
        )
      ),
      React.createElement('td', null, instr.no_show_limit || 3)
    ));
    return React.createElement('div', null,
      React.createElement('h2', null, 'Manage Departments'),
      message && React.createElement('div', { className: 'message' }, message),
      error && React.createElement('div', { className: 'message error' }, error),
      React.createElement('div', { className: 'card' },
        React.createElement('h3', null, 'Assign Instructors'),
        React.createElement('table', null,
          React.createElement('thead', null,
            React.createElement('tr', null,
              React.createElement('th', null, 'Instructor'),
              React.createElement('th', null, 'Department'),
              React.createElement('th', null, 'No-show limit')
            )
          ),
          React.createElement('tbody', null, rows)
        )
      )
    );
  }

  /**
   * Instructor deduct points page.  Allows instructors to subtract points
   * from students and requires a reason for the deduction.  The list of
   * students and their current point balances is loaded on mount.  When
   * the instructor clicks the "Deduct" button, they are prompted for
   * the number of points and a reason.  The backend enforces that
   * points are positive and a reason is provided.
   */
  function InstructorDeductPoints({ user }) {
    const [students, setStudents] = React.useState([]);
    const [message, setMessage] = React.useState('');
    const [error, setError] = React.useState('');
    // Load students on mount
    React.useEffect(() => {
      fetch('/api/users?role=student')
        .then(res => res.json())
        .then(data => {
          if (data.status === 'ok') setStudents(data.users);
        });
    }, []);
    // Deduct points from a specific student
    const deduct = (studentId) => {
      const pts = parseInt(prompt('Enter points to deduct:', '10'), 10);
      if (!pts || isNaN(pts) || pts <= 0) return;
      let reason = prompt('Enter reason for deduction:', '');
      if (reason === null) return;
      reason = reason.trim();
      if (!reason) {
        alert('A reason is required to deduct points');
        return;
      }
      fetch('/api/deduct_points', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ instructor_id: user.id, student_id: studentId, points: pts, reason: reason })
      })
        .then(res => res.json())
        .then(data => {
          if (data.status === 'ok') {
            setMessage('Points deducted');
            setError('');
            // Update the student's points in local list
            setStudents(students.map(s => s.id === studentId ? { ...s, points: data.points } : s));
          } else {
            setError(data.message || 'Failed to deduct');
            setMessage('');
          }
        })
        .catch(() => {
          setError('Failed to deduct');
          setMessage('');
        });
    };
    // Build table rows
    const rows = students.length === 0
      ? [React.createElement('tr', { key: 'empty' }, React.createElement('td', { colSpan: 4 }, 'No students found'))]
      : students.map(s => React.createElement('tr', { key: s.id },
        React.createElement('td', null, s.username),
        React.createElement('td', null, s.points),
        React.createElement('td', null, s.department_id || ''),
        React.createElement('td', null,
          React.createElement('button', { className: 'button', onClick: () => deduct(s.id) }, 'Deduct')
        )
      ));
    return React.createElement('div', null,
      React.createElement('h2', null, 'Deduct Points'),
      message && React.createElement('div', { className: 'message' }, message),
      error && React.createElement('div', { className: 'message error' }, error),
      React.createElement('div', { className: 'card' },
        React.createElement('h3', null, 'Students'),
        React.createElement('table', null,
          React.createElement('thead', null,
            React.createElement('tr', null,
              React.createElement('th', null, 'Student'),
              React.createElement('th', null, 'Points'),
              React.createElement('th', null, 'Dept'),
              React.createElement('th', null, '')
            )
          ),
          React.createElement('tbody', null, rows)
        )
      )
    );
  }

  /**
   * Instructor courses management page.  This page allows an instructor
   * to create new courses, view and manage existing courses, add
   * students to courses and schedule oral exam slots for a course.  The
   * list of all students is fetched on mount to populate dropdowns for
   * adding students.  Courses are fetched for the current instructor.
   */
  function InstructorCourses({ user }) {
    const [courses, setCourses] = React.useState([]);
    const [students, setStudents] = React.useState([]);
    const [selectedCourseId, setSelectedCourseId] = React.useState(null);
    const [newName, setNewName] = React.useState('');
    const [message, setMessage] = React.useState('');
    const [error, setError] = React.useState('');
    // Oral scheduling form state
    const [oralDate, setOralDate] = React.useState('');
    const [oralStart, setOralStart] = React.useState('');
    const [oralEnd, setOralEnd] = React.useState('');
    const [oralDuration, setOralDuration] = React.useState(15);
    const [priorityDuration, setPriorityDuration] = React.useState('');
    // Load courses and students on mount
    React.useEffect(() => {
      // Load instructor courses
      fetch('/api/courses?instructor_id=' + user.id)
        .then(res => res.json())
        .then(data => {
          if (data.status === 'ok') setCourses(data.courses);
        });
      // Load all students for adding to courses
      fetch('/api/users?role=student')
        .then(res => res.json())
        .then(data => {
          if (data.status === 'ok') setStudents(data.users);
        });
    }, [user && user.id]);
    // Get selected course object
    const selectedCourse = courses.find(c => c.id === selectedCourseId) || null;
    // Create a new course
    const createCourse = (e) => {
      e.preventDefault();
      setMessage('');
      setError('');
      const name = newName.trim();
      if (!name) return;
      fetch('/api/courses', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ instructor_id: user.id, name: name })
      })
        .then(res => res.json())
        .then(data => {
          if (data.status === 'ok') {
            setCourses([...courses, data.course]);
            setNewName('');
            setMessage('Course created successfully');
          } else {
            setError(data.message || 'Failed to create course');
          }
        })
        .catch(() => setError('Failed to create course'));
    };
    // Add a student to the selected course
    const addStudentToCourse = (studentId) => {
      if (!selectedCourse) return;
      fetch('/api/courses/add_student', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ instructor_id: user.id, course_id: selectedCourse.id, student_id: studentId })
      })
        .then(res => res.json())
        .then(data => {
          if (data.status === 'ok') {
            // Update local courses list
            setCourses(courses.map(c => c.id === selectedCourse.id ? data.course : c));
            setMessage('Student added');
            setError('');
          } else {
            setError(data.message || 'Failed to add student');
          }
        })
        .catch(() => setError('Failed to add student'));
    };
    // Schedule oral exam slots for the selected course
    const scheduleOral = (e) => {
      e.preventDefault();
      if (!selectedCourse) return;
      setMessage('');
      setError('');
      const dur = parseInt(oralDuration, 10);
      const pri = priorityDuration ? parseInt(priorityDuration, 10) : null;
      if (!oralDate || !oralStart || !oralEnd || !dur || isNaN(dur) || dur <= 0) {
        setError('Please fill all fields correctly');
        return;
      }
      const payload = {
        instructor_id: user.id,
        course_id: selectedCourse.id,
        date: oralDate,
        start_time: oralStart,
        end_time: oralEnd,
        duration: dur
      };
      if (pri && pri > 0) payload.priority_duration = pri;
      fetch('/api/oral_slots', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify(payload)
      })
        .then(res => res.json())
        .then(data => {
          if (data.status === 'ok') {
            setMessage('Oral slots created');
            setError('');
            // Reset form
            setOralDate('');
            setOralStart('');
            setOralEnd('');
            setOralDuration(15);
            setPriorityDuration('');
          } else {
            setError(data.message || 'Failed to create slots');
          }
        })
        .catch(() => setError('Failed to create slots'));
    };
    // Determine student options not already in course
    const availableStudents = selectedCourse ? students.filter(s => !selectedCourse.students.includes(s.id)) : [];

    // Remove a student from the selected course
    const removeStudentFromCourse = (studentId) => {
      if (!selectedCourse) return;
      fetch('/api/courses/remove_student', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ instructor_id: user.id, course_id: selectedCourse.id, student_id: studentId })
      })
        .then(res => res.json())
        .then(data => {
          if (data.status === 'ok') {
            setCourses(courses.map(c => c.id === selectedCourse.id ? data.course : c));
            setMessage('Student removed');
            setError('');
          } else {
            setError(data.message || 'Failed to remove student');
          }
        })
        .catch(() => setError('Failed to remove student'));
    };

    // Delete the selected course
    const deleteSelectedCourse = () => {
      if (!selectedCourse) return;
      if (!confirm('Are you sure you want to delete this course? This will remove all associated oral slots and bookings.')) return;
      fetch('/api/courses/delete', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ instructor_id: user.id, course_id: selectedCourse.id })
      })
        .then(res => res.json())
        .then(data => {
          if (data.status === 'ok') {
            // Remove course from state and clear selection
            setCourses(courses.filter(c => c.id !== selectedCourse.id));
            setSelectedCourseId(null);
            setMessage('Course deleted');
            setError('');
          } else {
            setError(data.message || 'Failed to delete course');
          }
        })
        .catch(() => setError('Failed to delete course'));
    };
    return React.createElement('div', null,
      React.createElement('h2', null, 'Courses Management'),
      message && React.createElement('div', { className: 'message' }, message),
      error && React.createElement('div', { className: 'message error' }, error),
      // Form to create a new course
      React.createElement('form', { onSubmit: createCourse, className: 'card', style: { marginBottom: '20px' } },
        React.createElement('h3', null, 'Create New Course'),
        React.createElement('div', { className: 'form-group' },
          React.createElement('label', null, 'Course Name'),
          React.createElement('input', {
            type: 'text', value: newName, onChange: e => setNewName(e.target.value), required: true
          })
        ),
        React.createElement('button', { type: 'submit', className: 'button' }, 'Create Course')
      ),
      // List of courses
      React.createElement('div', { className: 'card', style: { marginBottom: '20px' } },
        React.createElement('h3', null, 'Your Courses'),
        courses.length === 0 ?
          React.createElement('p', null, 'No courses yet') :
          React.createElement('ul', { style: { listStyle: 'none', paddingLeft: 0 } },
            courses.map(c => React.createElement('li', { key: c.id, style: { marginBottom: '8px' } },
              React.createElement('button', {
                className: 'button',
                style: { marginRight: '10px', backgroundColor: selectedCourseId === c.id ? '#9e1b20' : '#bf2427' },
                onClick: () => setSelectedCourseId(c.id)
              }, selectedCourseId === c.id ? 'Selected' : 'Select'),
              React.createElement('strong', null, c.name), ' (', (c.students || []).length, ' students)'
            ))
          )
      ),
      // If a course is selected, show management options
      selectedCourse && React.createElement('div', { className: 'card' },
        React.createElement('h3', null, 'Manage Course: ', selectedCourse.name),
        // Student list
        React.createElement('div', { style: { marginBottom: '15px' } },
          React.createElement('h4', null, 'Students'),
          (selectedCourse.students || []).length === 0 ?
            React.createElement('p', null, 'No students added') :
            React.createElement('ul', { style: { listStyle: 'disc', paddingLeft: '20px' } },
              selectedCourse.students.map(sid => {
                const stu = students.find(st => st.id === sid);
                const name = stu ? stu.username : 'Student ' + sid;
                return React.createElement('li', { key: sid, style: { display: 'flex', alignItems: 'center', justifyContent: 'space-between', marginBottom: '4px' } },
                  React.createElement('span', null, name),
                  React.createElement('button', {
                    className: 'button',
                    style: { padding: '2px 6px', fontSize: '12px' },
                    onClick: () => removeStudentFromCourse(sid)
                  }, 'Remove')
                );
              })
            )
        ),
        // Add student dropdown
        React.createElement('div', { className: 'form-group' },
          React.createElement('label', null, 'Add Student'),
          availableStudents.length === 0 ? React.createElement('p', null, 'No available students') :
            React.createElement('select', {
              onChange: e => {
                const val = e.target.value;
                if (val) {
                  addStudentToCourse(parseInt(val, 10));
                  // reset selection
                  e.target.value = '';
                }
              }
            },
              React.createElement('option', { value: '' }, 'Select student'),
              availableStudents.map(st => React.createElement('option', { key: st.id, value: st.id }, st.username))
            )
        ),
        // Oral exam scheduling form
        React.createElement('div', { style: { marginTop: '20px' } },
          React.createElement('h4', null, 'Schedule Oral Exam'),
          React.createElement('form', { onSubmit: scheduleOral },
            React.createElement('div', { className: 'form-group' },
              React.createElement('label', null, 'Date'),
              React.createElement('input', { type: 'date', value: oralDate, onChange: e => setOralDate(e.target.value), required: true })
            ),
            React.createElement('div', { className: 'form-group' },
              React.createElement('label', null, 'Start Time'),
              React.createElement('input', { type: 'time', value: oralStart, onChange: e => setOralStart(e.target.value), required: true })
            ),
            React.createElement('div', { className: 'form-group' },
              React.createElement('label', null, 'End Time'),
              React.createElement('input', { type: 'time', value: oralEnd, onChange: e => setOralEnd(e.target.value), required: true })
            ),
            React.createElement('div', { className: 'form-group' },
              React.createElement('label', null, 'Slot Duration (minutes)'),
              React.createElement('input', { type: 'number', min: 1, value: oralDuration, onChange: e => setOralDuration(e.target.value), required: true })
            ),
            React.createElement('div', { className: 'form-group' },
              React.createElement('label', null, 'Priority Window (minutes, optional)'),
              React.createElement('input', { type: 'number', min: 1, value: priorityDuration, onChange: e => setPriorityDuration(e.target.value) })
            ),
            React.createElement('button', { type: 'submit', className: 'button' }, 'Create Oral Slots')
          )
        ),
        // Delete course button
        React.createElement('div', { style: { marginTop: '15px' } },
          React.createElement('button', {
            type: 'button',
            className: 'button',
            onClick: deleteSelectedCourse,
            style: { backgroundColor: '#c62828', color: '#fff' }
          }, 'Delete Course')
        )
      )
    );
  }

  /**
   * Calendar page component shared by students and instructors.  Shows a
   * monthly overview with a red dot on days that have events (bookings
   * for students or slots for instructors).  Hovering over a date
   * reveals the specific times and descriptions.  This component
   * supports basic month navigation.
   */
  function CalendarPage({ user }) {
    // eventsMap maps date strings (YYYY-MM-DD) to arrays of event descriptions
    const [eventsMap, setEventsMap] = React.useState({});
    const [year, setYear] = React.useState(() => new Date().getFullYear());
    const [month, setMonth] = React.useState(() => new Date().getMonth());
    // Load events when user or month changes
    React.useEffect(() => {
      const loadEvents = async () => {
        const map = {};
        if (user.role === 'student') {
          const res = await fetch('/api/bookings?user_id=' + user.id);
          const data = await res.json();
          if (data.status === 'ok') {
            (data.bookings || []).forEach(b => {
              if (!b.slot) return;
              const d = b.slot.date;
              const desc = `${b.slot.start_time}-${b.slot.end_time} ${b.slot.type}`;
              if (!map[d]) map[d] = [];
              map[d].push(desc);
            });
          }
        } else if (user.role === 'instructor') {
          // Load all slots and filter by instructor
          const res = await fetch('/api/slots');
          const data = await res.json();
          if (data.status === 'ok') {
            // Optionally load course names for improved descriptions
            let courseMap = {};
            try {
              const resC = await fetch('/api/courses?instructor_id=' + user.id);
              const dataC = await resC.json();
              if (dataC.status === 'ok') {
                dataC.courses.forEach(c => {
                  courseMap[c.id] = c.name;
                });
              }
            } catch {}
            (data.slots || []).forEach(s => {
              if (s.instructor_id !== user.id) return;
              const d = s.date;
              let desc = `${s.start_time}-${s.end_time} ${s.type}`;
              if (s.course_id && courseMap[s.course_id]) {
                desc += ` (${courseMap[s.course_id]})`;
              }
              if (!map[d]) map[d] = [];
              map[d].push(desc);
            });
          }
        }
        setEventsMap(map);
      };
      loadEvents();
    }, [user && user.id]);
    // Helpers to build calendar grid
    const dayNames = ['Sun', 'Mon', 'Tue', 'Wed', 'Thu', 'Fri', 'Sat'];
    const firstDay = new Date(year, month, 1);
    const firstIndex = firstDay.getDay();
    const daysInMonth = new Date(year, month + 1, 0).getDate();
    const prevMonthDays = firstIndex;
    const cells = [];
    // Fill empty cells for previous month
    for (let i = 0; i < prevMonthDays; i++) {
      cells.push(React.createElement('div', { key: 'empty-' + i, className: 'calendar-day' }, ''));
    }
    // Fill days of current month
    for (let day = 1; day <= daysInMonth; day++) {
      const dateObj = new Date(year, month, day);
      const iso = dateObj.toISOString().slice(0, 10);
      const events = eventsMap[iso] || [];
      const tooltip = events.length > 0 ? events.join('\n') : '';
      cells.push(
        React.createElement('div', { key: iso, className: 'calendar-day' },
          React.createElement('span', { className: 'date-number' }, day),
          events.length > 0 && React.createElement('span', { className: 'dot' }),
          events.length > 0 && React.createElement('div', { className: 'tooltip' },
            events.map((ev, idx) => React.createElement('div', { key: idx }, ev))
          )
        )
      );
    }
    // Handlers to navigate months
    const prevMonth = () => {
      setMonth(m => {
        if (m === 0) {
          setYear(y => y - 1);
          return 11;
        }
        return m - 1;
      });
    };
    const nextMonth = () => {
      setMonth(m => {
        if (m === 11) {
          setYear(y => y + 1);
          return 0;
        }
        return m + 1;
      });
    };
    const monthName = new Date(year, month, 1).toLocaleString('default', { month: 'long' });
    return React.createElement('div', null,
      React.createElement('h2', null, 'Calendar'),
      React.createElement('div', { style: { display: 'flex', alignItems: 'center', justifyContent: 'space-between', marginBottom: '10px' } },
        React.createElement('button', { className: 'button', onClick: prevMonth, style: { padding: '4px 8px' } }, '<'),
        React.createElement('h3', { style: { margin: '0 10px' } }, monthName + ' ' + year),
        React.createElement('button', { className: 'button', onClick: nextMonth, style: { padding: '4px 8px' } }, '>')
      ),
      // Day headers
      React.createElement('div', { className: 'calendar' },
        dayNames.map((dn, idx) => React.createElement('div', { key: 'hdr-' + idx, className: 'day-header' }, dn)),
        cells
      )
    );
  }

  /** Landing page shown to unauthenticated users */
  function Landing() {
    // Landing page redesigned to be more professional and informative
    return React.createElement(
      'div',
      { className: 'landing' },
      // Hero section with headline and tagline
      React.createElement(
        'section',
        { className: 'hero' },
        React.createElement('h1', null, 'Smart Academic Engagement Portal'),
        React.createElement(
          'p',
          null,
          'Welcome to the Smart Academic Engagement Portal. Manage your academic appointments, track participation points and redeem rewards.'
        ),
        React.createElement(
          'div',
          { className: 'cta-buttons' },
          React.createElement(Link, { to: '/login', className: 'button' }, 'Login'),
          React.createElement(Link, { to: '/signup', className: 'button' }, 'Sign Up')
        )
      ),
      // Features section highlighting roles
      React.createElement(
        'section',
        { className: 'features' },
        // Student feature card
        React.createElement(
          'div',
          { className: 'feature-card' },
          React.createElement('i', { className: 'fa fa-user-graduate' }),
          React.createElement('h3', null, 'Students'),
          React.createElement('p', null, 'Book appointments, track schedule, earn rewards')
        ),
        // Instructor feature card
        React.createElement(
          'div',
          { className: 'feature-card' },
          React.createElement('i', { className: 'fa fa-chalkboard-teacher' }),
          React.createElement('h3', null, 'Instructors'),
          React.createElement('p', null, 'Set availability, manage bookings, award points')
        ),
        // Administrator feature card
        React.createElement(
          'div',
          { className: 'feature-card' },
          React.createElement('i', { className: 'fa fa-user-shield' }),
          React.createElement('h3', null, 'Administrators'),
          React.createElement('p', null, 'Manage departments, users and rewards')
        )
      )
    );
  }

  /** Change password page.  Allows users to update their password.  If the user was
   *  created with a default password, they will be forced to change it on
   *  first login.  Requires the current password for verification unless
   *  the user has the ``needs_password_change`` flag set.  After a
   *  successful change the flag is cleared and the user is redirected
   *  to the dashboard.
   */
  function ChangePassword({ user, setUser }) {
    const [current, setCurrent] = React.useState('');
    const [newPwd, setNewPwd] = React.useState('');
    const [confirm, setConfirm] = React.useState('');
    const [error, setError] = React.useState('');
    const [message, setMessage] = React.useState('');
    const history = useHistory();
    // Determine whether to ask for current password.  If needs_password_change
    // is true we skip asking for current password.
    const requireCurrent = !user.needs_password_change;

    const handleSubmit = (e) => {
      e.preventDefault();
      setError('');
      setMessage('');
      if (newPwd !== confirm) {
        setError('Passwords do not match');
        return;
      }
      // Client side policy check: at least 6 characters with uppercase and special
      const hasUpper = /[A-Z]/.test(newPwd);
      const hasSpecial = /[^a-zA-Z0-9]/.test(newPwd);
      if (newPwd.length < 6 || !hasUpper || !hasSpecial) {
        setError('Password must be at least 6 characters and include uppercase and special character');
        return;
      }
      fetch('/api/change_password', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({
          user_id: user.id,
          current_password: requireCurrent ? current : undefined,
          new_password: newPwd
        })
      })
        .then(res => res.json())
        .then(data => {
          if (data.status === 'ok') {
            setMessage('Password updated successfully');
            // Update user in state and localStorage
            const updatedUser = data.user;
            window.localStorage.setItem('user', JSON.stringify(updatedUser));
            setUser(updatedUser);
            // Redirect to dashboard
            history.push('/');
          } else {
            setError(data.message || 'Failed to change password');
          }
        })
        .catch(() => setError('Failed to change password'));
    };
    return (
      React.createElement('div', { className: 'change-password-page', style: { maxWidth: '500px', margin: '40px auto' } },
        React.createElement('h2', null, 'Change Password'),
        message && React.createElement('div', { className: 'message' }, message),
        error && React.createElement('div', { className: 'message error' }, error),
        React.createElement('form', { onSubmit: handleSubmit },
          requireCurrent && React.createElement('div', { className: 'form-group' },
            React.createElement('label', null, 'Current Password'),
            React.createElement('input', {
              type: 'password',
              value: current,
              onChange: e => setCurrent(e.target.value),
              required: true
            })
          ),
          React.createElement('div', { className: 'form-group' },
            React.createElement('label', null, 'New Password'),
            React.createElement('input', {
              type: 'password',
              value: newPwd,
              onChange: e => setNewPwd(e.target.value),
              required: true,
              placeholder: 'At least 6 chars, 1 uppercase & special'
            })
          ),
          React.createElement('div', { className: 'form-group' },
            React.createElement('label', null, 'Confirm New Password'),
            React.createElement('input', {
              type: 'password',
              value: confirm,
              onChange: e => setConfirm(e.target.value),
              required: true
            })
          ),
          React.createElement('button', { type: 'submit', className: 'button', style: { width: '100%' } }, 'Update Password')
        )
      )
    );
  }

  /** Admin dashboard listing rewards and simple management */
  function AdminDashboard({ user }) {
    const [rewards, setRewards] = React.useState([]);
    // Load rewards for admin dashboard on mount
    React.useEffect(() => {
      fetch('/api/rewards')
        .then(res => res.json())
        .then(data => {
          if (data.status === 'ok') setRewards(data.rewards);
        });
    }, []);

    // Build rows for rewards table
    const rewardRows =
      rewards.length === 0
        ? [
            React.createElement(
              'tr',
              { key: 'empty' },
              React.createElement('td', { colSpan: 3 }, 'No rewards')
            )
          ]
        : rewards.map(r =>
            React.createElement(
              'tr',
              { key: r.id },
              React.createElement('td', null, r.name),
              React.createElement('td', null, r.description),
              React.createElement('td', null, r.cost)
            )
          );

    // Compose the admin dashboard page
    return React.createElement(
      'div',
      null,
      React.createElement('h2', null, 'Admin Dashboard'),
      React.createElement(
        'div',
        { className: 'card' },
        React.createElement('h3', null, 'Rewards'),
        React.createElement(
          'table',
          null,
          React.createElement(
            'thead',
            null,
            React.createElement(
              'tr',
              null,
              React.createElement('th', null, 'Name'),
              React.createElement('th', null, 'Description'),
              React.createElement('th', null, 'Cost')
            )
          ),
          React.createElement('tbody', null, rewardRows)
        )
      )
    );
  }

  /** Admin add reward page */
  function AdminAddReward({ user }) {
    const [name, setName] = React.useState('');
    const [description, setDescription] = React.useState('');
    const [cost, setCost] = React.useState('');
    const [code, setCode] = React.useState('');
    const [message, setMessage] = React.useState('');
    const [error, setError] = React.useState('');
    // Handle form submission for adding a reward
    const handleSubmit = (e) => {
      e.preventDefault();
      setMessage('');
      setError('');
      fetch('/api/rewards', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({
          admin_id: user.id,
          name: name,
          description: description,
          cost: parseInt(cost),
          code: code || undefined
        })
      })
        .then(res => res.json())
        .then(data => {
          if (data.status === 'ok') {
            setMessage('Reward added successfully');
            setName('');
            setDescription('');
            setCost('');
            setCode('');
          } else {
            setError(data.message || 'Failed to add reward');
          }
        });
    };

    // Compose the add reward form
    return React.createElement(
      'div',
      null,
      React.createElement('h2', null, 'Add Reward'),
      message && React.createElement('div', { className: 'message' }, message),
      error && React.createElement('div', { className: 'message error' }, error),
      React.createElement(
        'form',
        { onSubmit: handleSubmit, className: 'card' },
        React.createElement(
          'div',
          { className: 'form-group' },
          React.createElement('label', null, 'Name'),
          React.createElement('input', {
            type: 'text',
            value: name,
            onChange: e => setName(e.target.value),
            required: true
          })
        ),
        React.createElement(
          'div',
          { className: 'form-group' },
          React.createElement('label', null, 'Description'),
          React.createElement('input', {
            type: 'text',
            value: description,
            onChange: e => setDescription(e.target.value)
          })
        ),
        React.createElement(
          'div',
          { className: 'form-group' },
          React.createElement('label', null, 'Cost'),
          React.createElement('input', {
            type: 'number',
            min: 1,
            value: cost,
            onChange: e => setCost(e.target.value),
            required: true
          })
        ),
        React.createElement(
          'div',
          { className: 'form-group' },
          React.createElement('label', null, 'Code (optional)'),
          React.createElement('input', {
            type: 'text',
            value: code,
            onChange: e => setCode(e.target.value)
          })
        ),
        React.createElement('button', { type: 'submit', className: 'button' }, 'Add Reward')
      )
    );
  }

  /**
   * Notifications page for any user.  Displays a list of notifications
   * fetched from the backend and allows marking them as read.  Users
   * can mark all notifications as read with a single click.  Unread
   * notifications are highlighted.
   */
  function NotificationsPage({ user }) {
    const [notifications, setNotifications] = React.useState([]);
    const [loading, setLoading] = React.useState(true);
    const [error, setError] = React.useState('');
    // Fetch notifications on mount
    React.useEffect(() => {
      if (!user) return;
      fetch('/api/notifications?user_id=' + user.id)
        .then(res => res.json())
        .then(data => {
          if (data.status === 'ok') {
            setNotifications(data.notifications || []);
          } else {
            setError(data.message || 'Failed to load notifications');
          }
          setLoading(false);
        })
        .catch(() => {
          setError('Failed to load notifications');
          setLoading(false);
        });
    }, [user && user.id]);
    // Mark all notifications as read
    const markAllRead = () => {
      fetch('/api/notifications/mark', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ user_id: user.id })
      })
        .then(res => res.json())
        .then(data => {
          if (data.status === 'ok') {
            // Mark locally
            setNotifications(notifications.map(n => ({ ...n, read: true })));
          }
        });
    };
    // Render notifications list
    return React.createElement('div', null,
      React.createElement('h2', null, 'Notifications'),
      loading && React.createElement('p', null, 'Loading...'),
      error && React.createElement('div', { className: 'message error' }, error),
      React.createElement('div', { style: { marginBottom: '10px' } },
        notifications.length > 0 && React.createElement('button', { className: 'button', onClick: markAllRead }, 'Mark all as read')
      ),
      notifications.length === 0 && !loading
        ? React.createElement('p', null, 'No notifications')
        : notifications.map(n =>
            React.createElement('div', {
              key: n.id,
              className: 'notification-item' + (n.read ? ' read' : ' unread')
            },
              React.createElement('p', null, n.message),
              React.createElement('small', { style: { color: '#666' } }, new Date(n.timestamp).toLocaleString())
            )
          )
    );
  }

  /**
   * Suspension page displayed when a student has been temporarily suspended
   * due to exceeding the no‑show threshold.  It informs the user of
   * the suspension end date and prevents access to other features.
   */
  function SuspendedPage({ user }) {
    const untilDate = new Date(user.suspended_until);
    return (
      React.createElement('div', { className: 'suspended-page', style: { maxWidth: '600px', margin: '100px auto', textAlign: 'center' } },
        React.createElement('h2', null, 'Account Suspended'),
        React.createElement('p', null, 'You have exceeded the maximum number of no‑shows.'),
        React.createElement('p', null, 'Your booking privileges are suspended until ', untilDate.toLocaleString()),
        React.createElement('p', null, 'Please contact your instructor or administrator for more information.')
      )
    );
  }

  // Render application
  ReactDOM.render(React.createElement(App), document.getElementById('root'));
})();