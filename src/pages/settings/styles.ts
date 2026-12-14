import type React from 'react';

// Shared inline styles of the Settings page cards.
export const cardStyle: React.CSSProperties = {
  backgroundColor: 'var(--surface)',
  borderRadius: 'var(--radius-md)',
  boxShadow: 'var(--shadow-pop)',
  padding: '30px',
  maxWidth: '600px',
  marginTop: '30px'
};

export const inputStyle: React.CSSProperties = {
  width: '100%',
  padding: '11px 16px',
  backgroundColor: 'var(--surface-muted)',
  color: 'var(--text-primary)',
  border: 'none',
  borderRadius: '999px',
  fontFamily: 'inherit',
  fontSize: '14px'
};

export const labelStyle: React.CSSProperties = {
  display: 'block',
  marginBottom: '8px',
  color: 'var(--text-primary)',
  fontSize: '13px',
  fontWeight: 600
};

export const buttonStyle: React.CSSProperties = {
  background: 'var(--primary)',
  color: 'var(--secondary)',
  border: 'none',
  padding: '11px 22px',
  borderRadius: '999px',
  cursor: 'pointer',
  fontSize: '14px',
  fontWeight: 700,
  transition: 'transform 0.15s'
};

export const secondaryButtonStyle: React.CSSProperties = {
  background: 'var(--surface-muted)',
  color: 'var(--text-primary)',
  border: 'none',
  padding: '9px 16px',
  borderRadius: '999px',
  cursor: 'pointer',
  fontSize: '13px',
  fontWeight: 600,
  transition: 'transform 0.15s'
};

export const iconButtonStyle: React.CSSProperties = {
  ...secondaryButtonStyle,
  padding: '9px',
  display: 'flex',
  alignItems: 'center',
  justifyContent: 'center'
};

