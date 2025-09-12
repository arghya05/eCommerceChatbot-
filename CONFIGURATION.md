# Configuration Guide

This document explains how to configure the chatbot application for different environments.

## Quick Start

1. Copy the environment template:
   ```bash
   cp .env.template .env
   ```

2. Update the `.env` file with your specific configuration values.

3. Validate your configuration:
   ```bash
   python backend/validate_config.py
   ```

## Environment Files

The application supports multiple environment configurations:

- `.env` - Main environment file (used by default)
- `.env.development` - Development-specific settings
- `.env.production` - Production-specific settings
- `.env.template` - Template with all available options

## Required Configuration

### Email Configuration (Required for Authentication)

```bash
SMTP_HOST=smtp.gmail.com
SMTP_PORT=587
SMTP_USERNAME=your_email@gmail.com
SMTP_PASSWORD=your_app_password
SMTP_USE_TLS=true
SMTP_FROM_NAME=Chat & Shop
```

**Gmail Setup:**
1. Enable 2-factor authentication on your Gmail account
2. Generate an App Password: https://myaccount.google.com/apppasswords
3. Use the App Password (not your regular password) in `SMTP_PASSWORD`

### Security Configuration (Required)

```bash
SESSION_SECRET_KEY=your_session_secret_key_minimum_32_characters
JWT_SECRET_KEY=your_jwt_secret_key_minimum_32_characters
CSRF_SECRET_KEY=your_csrf_secret_key_minimum_32_characters
```

**Generate secure keys:**
```bash
# Generate random 32-character keys
python -c "import secrets; print(secrets.token_urlsafe(32))"
```

## Authentication Configuration

```bash
# Verification code expiry (in minutes)
AUTH_VERIFICATION_CODE_EXPIRY_MINUTES=15

# Password security
AUTH_PASSWORD_SALT_ROUNDS=12
BCRYPT_ROUNDS=12

# Login attempt limits
AUTH_MAX_LOGIN_ATTEMPTS=5
AUTH_LOCKOUT_DURATION_MINUTES=30

# Logging
AUTH_LOG_LEVEL=INFO
AUTH_LOG_FILE=logs/auth.log
```

## Database Configuration

```bash
DATABASE_URL=sqlite:///./data/chatbot.db
```

For production, consider using PostgreSQL:
```bash
DATABASE_URL=postgresql://user:password@localhost/chatbot
```

## Session Configuration

```bash
SESSION_COOKIE_NAME=chatbot_session
SESSION_TIMEOUT_HOURS=24
```

For production, use secure cookie names:
```bash
SESSION_COOKIE_NAME=__Host-chatbot_session
```

## Application Configuration

```bash
ENVIRONMENT=development  # or production
DEBUG=true              # false for production
LOG_LEVEL=INFO          # DEBUG, INFO, WARNING, ERROR
```

## CORS Configuration

```bash
# Development
ALLOWED_ORIGINS=http://localhost:3000,http://127.0.0.1:3000

# Production
ALLOWED_ORIGINS=https://yourdomain.com,https://www.yourdomain.com
```

## Rate Limiting

```bash
RATE_LIMIT_PER_MINUTE=60
RATE_LIMIT_PER_HOUR=1000
```

## Frontend Configuration

```bash
NEXT_PUBLIC_API_URL=http://localhost:8000
NEXT_PUBLIC_WS_URL=ws://localhost:8000
```

## Environment-Specific Settings

### Development Environment

- Use `.env.development` for development-specific settings
- More lenient rate limits
- Debug logging enabled
- Less secure settings for easier testing

### Production Environment

- Use `.env.production` for production settings
- Strict security settings
- Secure cookie configurations
- SSL/TLS requirements
- Monitoring and logging configurations

## Validation

Run the configuration validator to check your setup:

```bash
python backend/validate_config.py
```

This will check:
- ✅ All required configuration is present
- ✅ Email configuration is valid
- ✅ Security keys are properly set
- ✅ Database configuration is correct

## Troubleshooting

### Email Issues

1. **Authentication failed**: Check your Gmail App Password
2. **Connection timeout**: Verify SMTP host and port
3. **TLS errors**: Ensure `SMTP_USE_TLS=true`

### Security Issues

1. **Secret key too short**: Must be at least 32 characters
2. **Session issues**: Check `SESSION_SECRET_KEY` configuration
3. **CSRF errors**: Verify `CSRF_SECRET_KEY` is set

### Database Issues

1. **File not found**: Database will be created automatically
2. **Permission errors**: Check file/directory permissions
3. **Migration errors**: Check logs for specific migration issues

## Security Best Practices

1. **Never commit secrets**: Add `.env` to `.gitignore`
2. **Use strong keys**: Generate random 32+ character keys
3. **Rotate keys regularly**: Update secrets periodically
4. **Use HTTPS in production**: Configure SSL/TLS properly
5. **Restrict CORS origins**: Only allow trusted domains
6. **Monitor logs**: Check auth logs for suspicious activity

## Migration from Previous Versions

If upgrading from a previous version:

1. Backup your existing `.env` file
2. Copy new settings from `.env.template`
3. Run the configuration validator
4. Test authentication functionality
5. Check application logs for any issues

## Support

If you encounter configuration issues:

1. Run the configuration validator
2. Check the application logs
3. Verify your environment file syntax
4. Ensure all required services are running