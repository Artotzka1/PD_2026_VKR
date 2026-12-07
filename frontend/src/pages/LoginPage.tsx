import { useNavigate } from 'react-router-dom';

export default function LoginPage() {
  const navigate = useNavigate();

  return (
    <div className="min-h-screen flex flex-col" style={{ backgroundColor: 'var(--bg-page)' }}>
      {/* Header */}
      <header className="flex items-center justify-between px-6 py-4 border-b" style={{ borderColor: 'var(--border-soft, #D7DDE7)' }}>
        <div className="flex items-center gap-2">
          <span className="text-xl">🎓</span>
          <span className="font-semibold" style={{ color: 'var(--text-main)' }}>ВКР Нормоконтроль</span>
        </div>
        <a href="mailto:support@mospolytech.ru" className="text-sm hover:underline" style={{ color: 'var(--accent)' }}>
          Поддержка
        </a>
      </header>

      {/* Main */}
      <main className="flex-1 flex items-center justify-center px-4">
        <div
          className="w-full max-w-md p-8 rounded-xl shadow-sm"
          style={{ backgroundColor: 'var(--bg-card)' }}
        >
          <h1 className="text-3xl font-bold text-center mb-2" style={{ color: 'var(--text-main)' }}>
            Вход
          </h1>
          <p className="text-center text-sm mb-6" style={{ color: 'var(--text-secondary)' }}>
            Проверка ВКР по ГОСТ 7.32-2017
          </p>

          <div className="space-y-4">
            <div>
              <label className="block text-sm font-medium mb-1" style={{ color: 'var(--text-main)' }}>
                Электронная почта
              </label>
              <input
                type="email"
                placeholder="name@mospolytech.ru"
                className="w-full px-3 py-2 border rounded-md focus:outline-none focus:ring-2"
                style={{ borderColor: 'var(--border)', backgroundColor: '#fff' }}
              />
            </div>

            <div>
              <label className="block text-sm font-medium mb-1" style={{ color: 'var(--text-main)' }}>
                Пароль
              </label>
              <input
                type="password"
                placeholder="Введите пароль"
                className="w-full px-3 py-2 border rounded-md focus:outline-none focus:ring-2"
                style={{ borderColor: 'var(--border)', backgroundColor: '#fff' }}
              />
            </div>

            <div className="flex items-center justify-between text-sm">
              <label className="flex items-center gap-2" style={{ color: 'var(--text-secondary)' }}>
                <input type="checkbox" />
                Запомнить меня
              </label>
              <a href="#" className="hover:underline" style={{ color: 'var(--accent)' }}>
                Забыли пароль?
              </a>
            </div>

            <button
              onClick={() => navigate('/dashboard')}
              className="w-full py-2.5 rounded-md font-semibold text-white transition"
              style={{ backgroundColor: 'var(--accent)' }}
            >
              Войти
            </button>

            <div className="flex items-center gap-3 my-2">
              <div className="flex-1 h-px" style={{ backgroundColor: 'var(--border)' }} />
              <span className="text-xs" style={{ color: 'var(--text-secondary)' }}>или</span>
              <div className="flex-1 h-px" style={{ backgroundColor: 'var(--border)' }} />
            </div>

            <button
              onClick={() => navigate('/dashboard')}
              className="w-full py-2.5 rounded-md font-semibold border-2 transition hover:opacity-90"
              style={{ borderColor: 'var(--accent)', color: 'var(--accent)', backgroundColor: 'transparent' }}
            >
              Войти через корпоративную учётную запись
            </button>

            <p className="text-xs text-center mt-4" style={{ color: 'var(--text-secondary)' }}>
              Используйте почту @mospolytech.ru
            </p>
          </div>
        </div>
      </main>

      {/* Footer */}
      <footer className="text-center py-4 text-sm border-t" style={{ color: 'var(--text-secondary)', borderColor: 'var(--border-soft, #D7DDE7)' }}>
        © 2026 Московский Политех
      </footer>
    </div>
  );
}