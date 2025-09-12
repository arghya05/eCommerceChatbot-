"""
Email service for sending verification codes and other notifications.
"""
import asyncio
import random
import string
from typing import Optional
from email.mime.text import MIMEText
from email.mime.multipart import MIMEMultipart
import aiosmtplib
from pydantic import BaseModel, EmailStr


class EmailConfig(BaseModel):
    """Email configuration settings."""
    smtp_host: str = "smtp.gmail.com"
    smtp_port: int = 587
    smtp_username: str
    smtp_password: str
    use_tls: bool = True
    from_email: Optional[str] = None
    from_name: str = "Chat & Shop"


class EmailService:
    """Service for sending emails with SMTP configuration."""
    
    def __init__(self, config: EmailConfig):
        """
        Initialize email service with configuration.
        
        Args:
            config: Email configuration settings
        """
        self.config = config
        self.from_email = config.from_email or config.smtp_username
    
    def generate_verification_code(self, length: int = 6) -> str:
        """
        Generate a random verification code.
        
        Args:
            length: Length of the verification code (default: 6)
            
        Returns:
            Random numeric verification code
        """
        return ''.join(random.choices(string.digits, k=length))
    
    def create_verification_email(self, email: str, code: str) -> MIMEMultipart:
        """
        Create verification email with HTML template.
        
        Args:
            email: Recipient email address
            code: Verification code to include
            
        Returns:
            MIMEMultipart email message
        """
        msg = MIMEMultipart('alternative')
        msg['Subject'] = "Verify Your Email - Chat & Shop"
        msg['From'] = f"{self.config.from_name} <{self.from_email}>"
        msg['To'] = email
        
        # Plain text version
        text_content = f"""
        Welcome to Chat & Shop!
        
        Please verify your email address by entering this code:
        
        {code}
        
        This code will expire in 15 minutes.
        
        If you didn't create an account, please ignore this email.
        
        Best regards,
        The Chat & Shop Team
        """
        
        # HTML version
        html_content = f"""
        <!DOCTYPE html>
        <html>
        <head>
            <meta charset="utf-8">
            <meta name="viewport" content="width=device-width, initial-scale=1.0">
            <title>Verify Your Email</title>
            <style>
                body {{
                    font-family: Arial, sans-serif;
                    line-height: 1.6;
                    color: #333;
                    max-width: 600px;
                    margin: 0 auto;
                    padding: 20px;
                }}
                .header {{
                    background: linear-gradient(135deg, #667eea 0%, #764ba2 100%);
                    color: white;
                    padding: 30px;
                    text-align: center;
                    border-radius: 10px 10px 0 0;
                }}
                .content {{
                    background: #f9f9f9;
                    padding: 30px;
                    border-radius: 0 0 10px 10px;
                }}
                .code-box {{
                    background: white;
                    border: 2px solid #667eea;
                    border-radius: 8px;
                    padding: 20px;
                    text-align: center;
                    margin: 20px 0;
                }}
                .verification-code {{
                    font-size: 32px;
                    font-weight: bold;
                    color: #667eea;
                    letter-spacing: 8px;
                    font-family: 'Courier New', monospace;
                }}
                .footer {{
                    text-align: center;
                    margin-top: 20px;
                    color: #666;
                    font-size: 14px;
                }}
            </style>
        </head>
        <body>
            <div class="header">
                <h1>🛒 Chat & Shop</h1>
                <p>Welcome! Please verify your email address</p>
            </div>
            <div class="content">
                <h2>Email Verification Required</h2>
                <p>Thank you for signing up for Chat & Shop! To complete your registration, please enter the verification code below:</p>
                
                <div class="code-box">
                    <div class="verification-code">{code}</div>
                </div>
                
                <p><strong>Important:</strong> This code will expire in 15 minutes for security reasons.</p>
                
                <p>If you didn't create an account with us, please ignore this email. Your email address will not be used for anything else.</p>
                
                <div class="footer">
                    <p>Best regards,<br>The Chat & Shop Team</p>
                </div>
            </div>
        </body>
        </html>
        """
        
        # Attach both versions
        text_part = MIMEText(text_content, 'plain')
        html_part = MIMEText(html_content, 'html')
        
        msg.attach(text_part)
        msg.attach(html_part)
        
        return msg
    
    async def send_verification_email(self, email: str, code: str) -> bool:
        """
        Send verification email with the provided code.
        
        Args:
            email: Recipient email address
            code: Verification code to send
            
        Returns:
            True if email was sent successfully, False otherwise
        """
        try:
            # Create email message
            message = self.create_verification_email(email, code)
            
            # Send email using aiosmtplib
            await aiosmtplib.send(
                message,
                hostname=self.config.smtp_host,
                port=self.config.smtp_port,
                start_tls=self.config.use_tls,
                username=self.config.smtp_username,
                password=self.config.smtp_password,
            )
            
            return True
            
        except Exception as e:
            # Log error in production, for now just return False
            print(f"Failed to send email to {email}: {str(e)}")
            return False
    
    async def send_verification_email_with_code_generation(self, email: str) -> Optional[str]:
        """
        Generate a verification code and send it via email.
        
        Args:
            email: Recipient email address
            
        Returns:
            Generated verification code if successful, None if failed
        """
        code = self.generate_verification_code()
        success = await self.send_verification_email(email, code)
        
        if success:
            return code
        return None
    
    async def test_connection(self) -> bool:
        """
        Test SMTP connection without sending an email.
        
        Returns:
            True if connection successful, False otherwise
        """
        try:
            smtp = aiosmtplib.SMTP(
                hostname=self.config.smtp_host,
                port=self.config.smtp_port,
                use_tls=self.config.use_tls
            )
            
            await smtp.connect()
            await smtp.login(self.config.smtp_username, self.config.smtp_password)
            await smtp.quit()
            
            return True
            
        except Exception as e:
            print(f"SMTP connection test failed: {str(e)}")
            return False