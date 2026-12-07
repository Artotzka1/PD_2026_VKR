import { useState, useEffect } from 'react';
import { useNavigate } from 'react-router-dom';
import { createJob, getJobStatus } from '../api/client';

interface HistoryItem {
  id: string;
  name: string;
  date: string;
  profile: string;
  status: 'ok' | 'error' | 'processing';
  count: number;
  label: string;
}

const STORAGE_KEY = 'vkr_history';

export default function DashboardPage() {
  const navigate = useNavigate();
  const [file, setFile] = useState<File | null>(null);
  const [loading, setLoading] = useState(false);
  const [progress, setProgress] = useState(0);
  const [status, setStatus] = useState('');
  const [history, setHistory] = useState<HistoryItem[]>(() => {
    const saved = localStorage.getItem(STORAGE_KEY);
    return saved ? JSON.parse(saved) : [];
  });

  useEffect(() => {
    localStorage.setItem(STORAGE_KEY, JSON.stringify(history));
  }, [history]);

  const handleFileSelect = (e: React.ChangeEvent<HTMLInputElement>) => {
    if (e.target.files?.[0]) setFile(e.target.files[0]);
  };

  const handleUpload = async () => {
    if (!file) return;
    setLoading(true);
    setStatus('Загрузка файла...');
    setProgress(10);

    try {
      const formData = new FormData();
      formData.append('file', file);
      const response = await createJob(formData);
      const jobId = response.job_id;

      const pendingItem: HistoryItem = {
        id: jobId,
        name: file.name,
        date: new Date().toLocaleString('ru-RU', { day: '2-digit', month: '2-digit', year: 'numeric', hour: '2-digit', minute: '2-digit' }),
        profile: 'Требования кафедры 2025',
        status: 'processing',
        count: 0,
        label: 'обработок',
      };
      setHistory(prev => [pendingItem, ...prev]);

      setStatus('Проверка...');
      const pollInterval = setInterval(async () => {
        try {
          const statusResponse = await getJobStatus(jobId);
          console.log('Status response:', statusResponse); // Для отладки
          const s = statusResponse.status?.toUpperCase();
          if (s === 'COMPLETED' || s === 'SUCCESS' || s === 'DONE') {
            clearInterval(pollInterval);
            setProgress(100);
            setHistory(prev => prev.map(item =>
              item.id === jobId
                ? { ...item, status: 'ok', label: 'Проверено', count: 0 }
                : item
            ));
            navigate(`/report/${jobId}`);
          } else if (s === 'FAILED' || s === 'ERROR') {
            clearInterval(pollInterval);
            setStatus('Ошибка: ' + statusResponse.error_message);
            setLoading(false);
            setHistory(prev => prev.map(item =>
              item.id === jobId
                ? { ...item, status: 'error', label: 'ошибок', count: 1 }
                : item
            ));
          } else {
            setProgress(prev => Math.min(prev + 10, 90));
          }
        } catch (err) {
          console.error('Polling error:', err);
          clearInterval(pollInterval);
          setStatus('Ошибка проверки');
          setLoading(false);
        }
      }, 2000);
      
    } catch (err) {
      console.error('Upload error:', err);
      setStatus('Ошибка загрузки');
      setLoading(false);
    }
  };

  const getStatusBadge = (item: HistoryItem) => {
    if (item.status === 'ok') return { color: 'var(--valid-text)', text: `✓ ${item.label}` };
    if (item.status === 'error') return { color: 'var(--error-text)', text: `✕ ${item.count} ${item.label}` };
    return { color: 'var(--info-text)', text: `● ${item.count} ${item.label}` };
  };

  const handleDelete = (id: string) => {
    setHistory(prev => prev.filter(item => item.id !== id));
  };

  return (
    <div className="min-h-screen flex flex-col" style={{ backgroundColor: 'var(--bg-page)' }}>
      {/* Header */}
      <header className="flex items-center justify-between px-6 py-3 border-b" style={{ borderColor: 'var(--border-soft, #D7DDE7)' }}>
        <div className="flex items-center gap-2">
          <span className="text-xl">🎓</span>
          <span className="font-semibold" style={{ color: 'var(--text-main)' }}>ВКР Нормоконтроль</span>
        </div>
        <div className="flex items-center gap-4 text-sm">
          <a href="#" className="hover:underline" style={{ color: 'var(--accent)' }}>Поддержка</a>
          <span style={{ color: 'var(--text-secondary)' }}>🌙 Тёмная</span>
          <span style={{ color: 'var(--text-main)' }}>● Иванов А. А. - 231-361</span>
          <button className="hover:underline" style={{ color: 'var(--accent)' }}>Чат-бот</button>
          <button onClick={() => navigate('/')} className="hover:underline" style={{ color: 'var(--accent)' }}>Выйти</button>
        </div>
      </header>

      <main className="flex-1 max-w-6xl mx-auto w-full px-6 py-8 space-y-6">
        {/* Приветствие */}
        <div>
          <h1 className="text-2xl font-bold mb-1" style={{ color: 'var(--text-main)' }}>
            Здравствуйте, Александр!
          </h1>
          <p className="text-sm" style={{ color: 'var(--text-secondary)' }}>
            До защиты осталось 45 дней — успевайте пройти нормоконтроль без очередей
          </p>
          <div className="flex flex-wrap gap-2 mt-3">
            {['ГОСТ 7.32-2017', '39 правил', 'поля 30/15/20 мм', 'ТМН 14 пт', 'интервал 1,5'].map(tag => (
              <span
                key={tag}
                className="px-3 py-1 rounded-full text-xs font-medium border"
                style={{ backgroundColor: 'var(--bg-card)', color: 'var(--text-secondary)', borderColor: 'var(--border-soft, #D7DDE7)' }}
              >
                {tag}
              </span>
            ))}
          </div>
        </div>

        {/* Загрузка + превью */}
        <div className="grid grid-cols-3 gap-6">
          <div className="col-span-2 p-6 rounded-lg border" style={{ backgroundColor: 'var(--bg-card)', borderColor: 'var(--border-soft, #D7DDE7)' }}>
            <h2 className="text-lg font-semibold mb-4" style={{ color: 'var(--text-main)' }}>Загрузка документа</h2>

            <div className="mb-4">
              <label className="block text-xs font-medium mb-1" style={{ color: 'var(--text-secondary)' }}>Профиль проверки</label>
              <input
                type="text"
                defaultValue="Требования кафедры 2025"
                className="w-full px-3 py-2 border rounded-md text-sm"
                style={{ borderColor: 'var(--border)', backgroundColor: '#fff' }}
              />
            </div>

            <div
              className="border-2 border-dashed rounded-lg p-8 text-center cursor-pointer"
              style={{ borderColor: 'var(--border)' }}
              onClick={() => document.getElementById('file-input')?.click()}
            >
              <input
                type="file"
                accept=".docx"
                onChange={handleFileSelect}
                className="hidden"
                id="file-input"
              />
              <div className="text-3xl mb-2">📄</div>
              <div className="font-semibold text-sm" style={{ color: 'var(--text-main)' }}>
                {file ? file.name : 'Перетащите файл ВКР (.docx) сюда'}
              </div>
              <div className="text-xs mt-1" style={{ color: 'var(--text-secondary)' }}>
                или нажмите для выбора · до 50 МБ
              </div>
            </div>

            {file && (
              <button
                onClick={handleUpload}
                disabled={loading}
                className="w-full mt-4 py-2.5 rounded-md font-semibold text-white transition disabled:opacity-50"
                style={{ backgroundColor: 'var(--accent)' }}
              >
                {loading ? 'Проверка...' : 'Загрузить и проверить'}
              </button>
            )}

            {loading && (
              <div className="mt-4">
                <div className="flex justify-between text-xs mb-1" style={{ color: 'var(--text-secondary)' }}>
                  <span>{status}</span>
                  <span>{progress}%</span>
                </div>
                <div className="w-full rounded-full h-1.5" style={{ backgroundColor: 'var(--border-soft, #D7DDE7)' }}>
                  <div className="h-1.5 rounded-full transition-all" style={{ width: `${progress}%`, backgroundColor: 'var(--accent)' }} />
                </div>
              </div>
            )}

            <p className="text-xs text-center mt-3" style={{ color: 'var(--text-secondary)' }}>
              Проверка займёт 30-180 секунд.{' '}
              <a href="#" className="underline" style={{ color: 'var(--accent)' }}>Пример отчёта</a>
            </p>
          </div>

          {/* Превью листа А4 */}
          <div className="p-6 rounded-lg border flex flex-col items-center justify-center" style={{ backgroundColor: 'var(--bg-card)', borderColor: 'var(--border-soft, #D7DDE7)' }}>
            <div className="relative bg-white border border-gray-300 shadow-sm overflow-hidden" style={{ width: '180px', height: '255px' }}>
              <div className="absolute inset-0" style={{
                backgroundImage: 'repeating-linear-gradient(0deg, transparent, transparent 9px, #E5E7EB 9px, #E5E7EB 10px)',
              }} />
              <div className="absolute top-0 bottom-0 left-[30px] w-px bg-red-400" />
              <div className="absolute top-0 bottom-0 right-[15px] w-px bg-red-400" />
              <div className="absolute top-[20px] left-0 right-0 h-px bg-red-400" />
              <div className="absolute bottom-[20px] left-0 right-0 h-px bg-red-400" />
            </div>
            <p className="text-xs text-center mt-3" style={{ color: 'var(--text-secondary)' }}>
              Лист А4 · контрольные поля ГОСТ: слева 30 мм, справа 15 мм,<br />сверху и снизу 20 мм
            </p>
          </div>
        </div>

        {/* Цветовая индикация */}
        <div className="p-6 rounded-lg border" style={{ backgroundColor: 'var(--bg-card)', borderColor: 'var(--border-soft, #D7DDE7)' }}>
          <h3 className="text-lg font-semibold mb-3" style={{ color: 'var(--text-main)' }}>Цветовая индикация в отчётах</h3>
          <div className="flex gap-6 flex-wrap">
            <span className="flex items-center gap-2 text-sm font-medium" style={{ color: 'var(--error-text)' }}>
              <span className="w-3 h-3 rounded-full" style={{ backgroundColor: 'var(--error-text)' }} />
              ✕ Ошибка
            </span>
            <span className="flex items-center gap-2 text-sm font-medium" style={{ color: 'var(--warning-text)' }}>
              <span className="w-3 h-3 rounded-full" style={{ backgroundColor: 'var(--warning-text)' }} />
              ▲ Предупреждение
            </span>
            <span className="flex items-center gap-2 text-sm font-medium" style={{ color: 'var(--info-text)' }}>
              <span className="w-3 h-3 rounded-full" style={{ backgroundColor: 'var(--info-text)' }} />
              ⓘ Информация
            </span>
            <span className="flex items-center gap-2 text-sm font-medium" style={{ color: 'var(--valid-text)' }}>
              <span className="w-3 h-3 rounded-full" style={{ backgroundColor: 'var(--valid-text)' }} />
              ✓ Успех
            </span>
          </div>
        </div>

        {/* Последние проверки */}
        <div className="p-6 rounded-lg border" style={{ backgroundColor: 'var(--bg-card)', borderColor: 'var(--border-soft, #D7DDE7)' }}>
          <h3 className="text-lg font-semibold mb-4" style={{ color: 'var(--text-main)' }}>Последние проверки</h3>

          <div className="flex items-center gap-2 mb-4">
            <button className="px-4 py-1.5 rounded-md text-sm font-medium text-white" style={{ backgroundColor: 'var(--accent)' }}>
              Все проверки
            </button>
          </div>

          {history.length === 0 ? (
            <div className="text-center py-12" style={{ color: 'var(--text-secondary)' }}>
              <div className="text-4xl mb-2">📋</div>
              <p className="text-sm">Пока нет проверок. Загрузите документ, чтобы начать.</p>
            </div>
          ) : (
            <div className="bg-white rounded-md border" style={{ borderColor: 'var(--border-soft, #D7DDE7)' }}>
              {history.map((item, index) => {
                const badge = getStatusBadge(item);
                return (
                  <div
                    key={item.id}
                    className="flex items-center gap-4 px-4 py-3"
                    style={{ borderBottom: index < history.length - 1 ? '1px solid var(--border-soft, #D7DDE7)' : 'none' }}
                  >
                    <span className="text-xl">📄</span>
                    <div className="flex-1 min-w-0">
                      <div className="font-medium text-sm truncate" style={{ color: 'var(--text-main)' }}>{item.name}</div>
                      <div className="text-xs" style={{ color: 'var(--text-secondary)' }}>{item.date} · {item.profile}</div>
                    </div>
                    <span className="text-sm font-medium whitespace-nowrap" style={{ color: badge.color }}>{badge.text}</span>
                    <button
                      onClick={() => navigate(`/report/${item.id}`)}
                      className="px-3 py-1 border rounded text-xs hover:opacity-80"
                      style={{ borderColor: 'var(--border)', color: 'var(--text-main)' }}
                    >
                      Отчёт
                    </button>
                    <button
                      onClick={() => handleDelete(item.id)}
                      className="text-red-600 hover:text-red-800 text-lg font-bold px-2"
                      title="Удалить"
                    >
                      ×
                    </button>
                  </div>
                );
              })}
            </div>
          )}
        </div>
      </main>

      <footer className="text-center py-4 text-xs border-t" style={{ color: 'var(--text-secondary)', borderColor: 'var(--border-soft, #D7DDE7)' }}>
        © 2026 Московский Политех · PD_2026_VKR
      </footer>
    </div>
  );
}