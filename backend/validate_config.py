#!/usr/bin/env python3
"""
Configuration validation script for the chatbot application.
Run this script to check if all required configuration is properly set.
"""
import sys
from pathlib import Path
from config import get_settings, validate_required_config


def main():
    """Main validation function."""
    print("🔍 Validating chatbot configuration...")
    print("=" * 50)
    
    try:
        # Load settings
        settings = get_settings()
        print(f"✅ Configuration loaded successfully")
        print(f"📍 Environment: {settings.environment}")
        print(f"🐛 Debug mode: {'enabled' if settings.debug else 'disabled'}")
        print()
        
        # Check required configuration
        missing_config = validate_required_config()
        
        if missing_config:
            print("❌ Missing required configuration:")
            for item in missing_config:
                print(f"   - {item}")
            print()
            print("💡 Please update your .env file with the missing configuration.")
            print("   You can use .env.template as a reference.")
            return False
        else:
            print("✅ All required configuration is present")
        
        # Check email configuration
        email_config = settings.get_email_config()
        if email_config:
            print("✅ Email configuration is valid")
            print(f"   📧 SMTP Host: {email_config.smtp_host}:{email_config.smtp_port}")
            print(f"   👤 Username: {email_config.smtp_username}")
            print(f"   🔒 TLS: {'enabled' if email_config.use_tls else 'disabled'}")
        else:
            print("⚠️  Email configuration is incomplete")
            print("   Authentication features will be limited")
        
        # Check security configuration
        security_config = settings.get_security_config()
        if security_config:
            print("✅ Security configuration is valid")
            print(f"   🔐 Bcrypt rounds: {security_config.bcrypt_rounds}")
        else:
            print("❌ Security configuration is incomplete")
            print("   Missing JWT_SECRET_KEY, CSRF_SECRET_KEY, or SESSION_SECRET_KEY")
        
        # Check database configuration
        db_config = settings.get_database_config()
        print(f"✅ Database configuration: {db_config.url}")
        
        # Check database file exists (for SQLite)
        if db_config.url.startswith("sqlite:///"):
            db_path = Path(db_config.url.replace("sqlite:///", ""))
            if db_path.exists():
                print(f"✅ Database file exists: {db_path}")
            else:
                print(f"⚠️  Database file does not exist: {db_path}")
                print("   It will be created on first run")
        
        print()
        print("🎉 Configuration validation completed!")
        
        if missing_config or not email_config or not security_config:
            print("⚠️  Some issues were found. Please review the configuration.")
            return False
        else:
            print("✅ All configuration looks good!")
            return True
        
    except Exception as e:
        print(f"❌ Configuration validation failed: {e}")
        return False


if __name__ == "__main__":
    success = main()
    sys.exit(0 if success else 1)