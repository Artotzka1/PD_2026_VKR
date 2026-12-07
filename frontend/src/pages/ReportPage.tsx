import { useEffect, useState } from 'react';
import { useParams, useNavigate } from 'react-router-dom';
import { getReport } from '../api/client';

export default function ReportPage() {
  const { jobId } = useParams();
  const navigate = useNavigate();
  const [report, setReport] = useState<any>(null);
  const [loading, setLoading] = useState(true);

  useEffect(() => {
    const fetchReport = async () => {
      try {
        const data = await getReport(jobId!);
        setReport(data);
      } catch (error) {
        console.error('Ошибка загрузки отчёта:', error);
      } finally {
        setLoading(false);
      }
    };
    fetchReport();
  }, [jobId]);

  if (loading) {
    return (
      <div className="min-h-screen flex items-center justify-center">
        <div style={{ color: 'var(--text-secondary)' }}>Загрузка отчёта...</div>
      </div>
    );
  }

  if (!report) {
    return (
      <div className="min-h-screen flex items-center justify-center">
        <div style={{ color: 'var(--error-text)' }}>Отчёт не найден</div>
      </div>
    );
  }

  const getSeverityStyle = (severity: string) => {
    switch (severity) {
      case 'ERROR': return { backgroundColor: 'var(--error-bg)', color: 'var(--error-text)', borderLeft: '4px solid var(--error-text)' };
      case 'WARNING': return { backgroundColor: 'var(--warning-bg)', color: 'var(--warning-text)', borderLeft: '4px solid var(--warning-text)' };
      case 'INFO': return { backgroundColor: 'var(--info-bg)', color: 'var(--info-text)', borderLeft: '4px solid var(--info-text)' };
      default: return { backgroundColor: 'var(--valid-bg)', color: 'var(--valid-text)', borderLeft: '4px solid var(--valid-text)' };
    }
  };

  return (
    <div className="min-h-screen p-8" style={{ backgroundColor: 'var(--bg-page)' }}>
      <header className="flex justify-between items-center mb-8">
        <h1 className="text-2xl font-bold" style={{ color: 'var(--text-main)' }}>Отчёт о проверке</h1>
        <button onClick={() => navigate('/dashboard')} className="hover:underline" style={{ color: 'var(--accent)' }}>
          ← К загрузке
        </button>
      </header>

      <div className="max-w-4xl mx-auto">
        <div className="p-6 rounded-lg shadow mb-6" style={{ backgroundColor: 'var(--bg-card)' }}>
          <h2 className="text-xl font-semibold mb-2" style={{ color: 'var(--text-main)' }}>{report.filename}</h2>
          <p className="text-sm mb-4" style={{ color: 'var(--text-secondary)' }}>{report.summary}</p>
          
          <div className="grid grid-cols-4 gap-4 mb-6">
            <div className="p-4 rounded text-center" style={{ backgroundColor: 'var(--error-bg)' }}>
              <div className="text-2xl font-bold" style={{ color: 'var(--error-text)' }}>{report.total_errors}</div>
              <div className="text-sm" style={{ color: 'var(--error-text)' }}>Ошибок</div>
            </div>
            <div className="p-4 rounded text-center" style={{ backgroundColor: 'var(--warning-bg)' }}>
              <div className="text-2xl font-bold" style={{ color: 'var(--warning-text)' }}>{report.total_warnings}</div>
              <div className="text-sm" style={{ color: 'var(--warning-text)' }}>Замечаний</div>
            </div>
            <div className="p-4 rounded text-center" style={{ backgroundColor: 'var(--info-bg)' }}>
              <div className="text-2xl font-bold" style={{ color: 'var(--info-text)' }}>{report.stats?.total_paragraphs || 0}</div>
              <div className="text-sm" style={{ color: 'var(--info-text)' }}>Абзацев</div>
            </div>
            <div className="p-4 rounded text-center" style={{ backgroundColor: 'var(--valid-bg)' }}>
              <div className="text-2xl font-bold" style={{ color: 'var(--valid-text)' }}>
                {report.is_valid ? '✓' : '✕'}
              </div>
              <div className="text-sm" style={{ color: 'var(--valid-text)' }}>
                {report.is_valid ? 'Пройдено' : 'Требует доработки'}
              </div>
            </div>
          </div>
        </div>

        <div className="space-y-4">
          {report.violations?.map((violation: any, index: number) => (
            <div
              key={index}
              className="p-4 rounded-lg shadow"
              style={getSeverityStyle(violation.severity)}
            >
              <div className="flex items-start justify-between mb-2">
                <div>
                  <span className="text-xs font-semibold" style={{ color: 'var(--text-secondary)' }}>
                    {violation.rule_id}
                  </span>
                  <h3 className="font-semibold" style={{ color: 'var(--text-main)' }}>{violation.message}</h3>
                </div>
                <span className="text-xs" style={{ color: 'var(--text-secondary)' }}>
                  {violation.location?.page_number && `Стр. ${violation.location.page_number}`}
                </span>
              </div>
              
              {violation.location?.snippet && (
                <div className="mt-2 p-2 rounded text-sm font-mono" style={{ backgroundColor: 'var(--bg-page)', color: 'var(--text-secondary)' }}>
                  {violation.location.snippet}
                </div>
              )}
              
              {(violation.actual_value || violation.expected_value) && (
                <div className="mt-2 text-sm">
                  {violation.actual_value && (
                    <span style={{ color: 'var(--error-text)' }}>Было: {violation.actual_value}</span>
                  )}
                  {violation.expected_value && (
                    <span className="ml-4" style={{ color: 'var(--valid-text)' }}>Ожидалось: {violation.expected_value}</span>
                  )}
                </div>
              )}
            </div>
          ))}
        </div>
      </div>
    </div>
  );
}