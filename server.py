#!/data/data/com.termux/files/usr/bin/python3
"""
Book Tracker Server for Termux
SQLite backend with image support
"""

import os
import json
import sqlite3
import base64
import mimetypes
import time
from http.server import HTTPServer, BaseHTTPRequestHandler
from urllib.parse import urlparse, parse_qs
import traceback

# Configuration
PORT = 8000
DB_FILE = 'books.db'
COVERS_DIR = 'covers'
STATIC_FILES = ['.html', '.css', '.js', '.png', '.jpg', '.jpeg', '.ico']

# Ensure covers directory exists
os.makedirs(COVERS_DIR, exist_ok=True)

# Initialize SQLite database
def init_database():
    conn = sqlite3.connect(DB_FILE)
    cursor = conn.cursor()
    
    # Create books table
    cursor.execute('''
    CREATE TABLE IF NOT EXISTS books (
        id TEXT PRIMARY KEY,
        title TEXT NOT NULL,
        author TEXT NOT NULL,
        status TEXT DEFAULT 'to-read',
        current_chapter INTEGER DEFAULT 0,
        total_chapters INTEGER DEFAULT 0,
        rating INTEGER DEFAULT 0,
        category TEXT DEFAULT '',
        notes TEXT DEFAULT '',
        cover_filename TEXT DEFAULT '',
        created_at INTEGER,
        updated_at INTEGER
    )
    ''')
    
    # Create indexes
    cursor.execute('CREATE INDEX IF NOT EXISTS idx_status ON books(status)')
    cursor.execute('CREATE INDEX IF NOT EXISTS idx_author ON books(author)')
    
    conn.commit()
    conn.close()
    print(f"Database initialized at {DB_FILE}")

# Book Tracker HTTP Handler
class BookTrackerHandler(BaseHTTPRequestHandler):
    
    def do_OPTIONS(self):
        """Handle CORS preflight requests"""
        self.send_response(200)
        self.send_header('Access-Control-Allow-Origin', '*')
        self.send_header('Access-Control-Allow-Methods', 'GET, POST, PUT, DELETE, OPTIONS')
        self.send_header('Access-Control-Allow-Headers', 'Content-Type')
        self.end_headers()
    
    def do_GET(self):
        """Handle GET requests"""
        parsed_path = urlparse(self.path)
        path = parsed_path.path
        
        try:
            # API Endpoints
            if path == '/api/books':
                self.handle_get_books()
            
            elif path.startswith('/api/book/'):
                book_id = path.split('/')[-1]
                self.handle_get_book(book_id)
            
            elif path.startswith('/covers/'):
                self.handle_get_cover(path)
            
            elif path == '/api/stats':
                self.handle_get_stats()
            
            # Static files
            elif any(path.endswith(ext) for ext in STATIC_FILES):
                self.handle_static_file(path)
            
            # Default to index.html for SPA
            else:
                self.handle_static_file('/index.html')
                
        except Exception as e:
            self.send_error(500, f"Server error: {str(e)}")
            print(f"GET Error: {e}")
            traceback.print_exc()
    
    def do_POST(self):
        """Handle POST requests"""
        parsed_path = urlparse(self.path)
        path = parsed_path.path
        
        try:
            content_length = int(self.headers['Content-Length'])
            post_data = self.rfile.read(content_length)
            
            if path == '/api/books':
                self.handle_post_book(post_data)
            
            elif path == '/api/upload-cover':
                self.handle_upload_cover(post_data)
            
            else:
                self.send_error(404, "Endpoint not found")
                
        except Exception as e:
            self.send_error(500, f"Server error: {str(e)}")
            print(f"POST Error: {e}")
            traceback.print_exc()
    
    def do_PUT(self):
        """Handle PUT requests for updating books"""
        parsed_path = urlparse(self.path)
        path = parsed_path.path
        
        if path.startswith('/api/book/'):
            try:
                book_id = path.split('/')[-1]
                content_length = int(self.headers['Content-Length'])
                put_data = self.rfile.read(content_length)
                self.handle_update_book(book_id, put_data)
            except Exception as e:
                self.send_error(500, f"Server error: {str(e)}")
                print(f"PUT Error: {e}")
    
    def do_DELETE(self):
        """Handle DELETE requests"""
        parsed_path = urlparse(self.path)
        path = parsed_path.path
        
        if path.startswith('/api/book/'):
            try:
                book_id = path.split('/')[-1]
                self.handle_delete_book(book_id)
            except Exception as e:
                self.send_error(500, f"Server error: {str(e)}")
                print(f"DELETE Error: {e}")
    
    # API Handlers
    def handle_get_books(self):
        """Get all books"""
        conn = sqlite3.connect(DB_FILE)
        conn.row_factory = sqlite3.Row
        cursor = conn.cursor()
        
        try:
            cursor.execute('SELECT * FROM books ORDER BY updated_at DESC')
            books = []
            for row in cursor.fetchall():
                book = dict(row)
                # Add cover URL if exists
                if book['cover_filename']:
                    book['coverUrl'] = f'/covers/{book["cover_filename"]}'
                else:
                    book['coverUrl'] = ''
                books.append(book)
            
            self.send_json_response(200, books)
        finally:
            conn.close()
    
    def handle_get_book(self, book_id):
        """Get single book by ID"""
        conn = sqlite3.connect(DB_FILE)
        conn.row_factory = sqlite3.Row
        cursor = conn.cursor()
        
        try:
            cursor.execute('SELECT * FROM books WHERE id = ?', (book_id,))
            row = cursor.fetchone()
            
            if row:
                book = dict(row)
                if book['cover_filename']:
                    book['coverUrl'] = f'/covers/{book["cover_filename"]}'
                else:
                    book['coverUrl'] = ''
                self.send_json_response(200, book)
            else:
                self.send_error(404, "Book not found")
        finally:
            conn.close()
    
    def handle_get_cover(self, path):
        """Serve cover image"""
        filename = path.split('/')[-1]
        cover_path = os.path.join(COVERS_DIR, filename)
        
        if os.path.exists(cover_path):
            with open(cover_path, 'rb') as f:
                content = f.read()
            
            # Determine content type
            mime_type, _ = mimetypes.guess_type(cover_path)
            if not mime_type:
                mime_type = 'image/jpeg'
            
            self.send_response(200)
            self.send_header('Content-Type', mime_type)
            self.send_header('Content-Length', str(len(content)))
            self.send_header('Cache-Control', 'public, max-age=86400')
            self.end_headers()
            self.wfile.write(content)
        else:
            self.send_error(404, "Cover not found")
    
    def handle_get_stats(self):
        """Get reading statistics"""
        conn = sqlite3.connect(DB_FILE)
        cursor = conn.cursor()
        
        try:
            # Total books
            cursor.execute('SELECT COUNT(*) FROM books')
            total_books = cursor.fetchone()[0]
            
            # Books by status
            cursor.execute('SELECT status, COUNT(*) FROM books GROUP BY status')
            status_counts = {row[0]: row[1] for row in cursor.fetchall()}
            
            # Total pages/chapters
            cursor.execute('SELECT SUM(current_chapter) FROM books')
            total_pages = cursor.fetchone()[0] or 0
            
            # Average progress
            cursor.execute('''
                SELECT AVG(CAST(current_chapter AS FLOAT) / NULLIF(total_chapters, 0)) * 100 
                FROM books 
                WHERE total_chapters > 0
            ''')
            avg_progress = cursor.fetchone()[0] or 0
            
            stats = {
                'totalBooks': total_books,
                'byStatus': status_counts,
                'totalPages': total_pages,
                'avgProgress': round(avg_progress, 1)
            }
            
            self.send_json_response(200, stats)
        finally:
            conn.close()
    
    def handle_post_book(self, post_data):
        """Add new book"""
        try:
            book_data = json.loads(post_data.decode('utf-8'))
            
            # Validate required fields
            if not book_data.get('title') or not book_data.get('author'):
                self.send_error(400, "Title and author are required")
                return
            
            # Generate ID if not provided
            if not book_data.get('id'):
                book_data['id'] = str(int(time.time() * 1000))
            
            # Handle cover image
            cover_filename = ''
            if book_data.get('coverData'):
                # Save cover image
                cover_data = book_data['coverData']
                if ',' in cover_data:
                    cover_data = cover_data.split(',')[1]
                
                cover_filename = f"{book_data['id']}.jpg"
                cover_path = os.path.join(COVERS_DIR, cover_filename)
                
                with open(cover_path, 'wb') as f:
                    f.write(base64.b64decode(cover_data))
                
                del book_data['coverData']  # Remove from database
            
            # Save to database
            conn = sqlite3.connect(DB_FILE)
            cursor = conn.cursor()
            
            current_time = int(time.time())
            
            # Fixed INSERT statement - 12 fields, 12 placeholders
            cursor.execute('''
                INSERT INTO books 
                (id, title, author, status, current_chapter, total_chapters, 
                 rating, category, notes, cover_filename, created_at, updated_at)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            ''', (
                book_data['id'],
                book_data['title'],
                book_data['author'],
                book_data.get('status', 'to-read'),
                book_data.get('currentChapter', 0),
                book_data.get('totalChapters', 0),
                book_data.get('rating', 0),
                book_data.get('category', ''),
                book_data.get('notes', ''),
                cover_filename,
                current_time,
                current_time
            ))
            
            conn.commit()
            conn.close()
            
            # Return success with book ID
            response = {
                'success': True,
                'id': book_data['id'],
                'coverUrl': f'/covers/{cover_filename}' if cover_filename else ''
            }
            self.send_json_response(201, response)
            
        except json.JSONDecodeError:
            self.send_error(400, "Invalid JSON data")
        except sqlite3.OperationalError as e:
            if "no such table" in str(e):
                # Try to initialize database if table doesn't exist
                init_database()
                self.send_error(500, "Database was re-initialized. Please try again.")
            else:
                raise
        except Exception as e:
            print(f"Error in handle_post_book: {e}")
            traceback.print_exc()
            self.send_error(500, f"Server error: {str(e)}")
    
    def handle_update_book(self, book_id, put_data):
        """Update existing book"""
        try:
            book_data = json.loads(put_data.decode('utf-8'))
            
            conn = sqlite3.connect(DB_FILE)
            cursor = conn.cursor()
            
            # Check if book exists
            cursor.execute('SELECT id FROM books WHERE id = ?', (book_id,))
            if not cursor.fetchone():
                conn.close()
                self.send_error(404, "Book not found")
                return
            
            # Handle cover update
            cover_filename = None
            if book_data.get('coverData'):
                # Save new cover
                cover_data = book_data['coverData']
                if ',' in cover_data:
                    cover_data = cover_data.split(',')[1]
                
                cover_filename = f"{book_id}.jpg"
                cover_path = os.path.join(COVERS_DIR, cover_filename)
                
                with open(cover_path, 'wb') as f:
                    f.write(base64.b64decode(cover_data))
                
                del book_data['coverData']
            
            current_time = int(time.time())
            
            # Fixed UPDATE statement - includes rating field
            cursor.execute('''
                UPDATE books SET
                title = ?, author = ?, status = ?, current_chapter = ?,
                total_chapters = ?, rating = ?, category = ?, notes = ?,
                updated_at = ?
                WHERE id = ?
            ''', (
                book_data.get('title', ''),
                book_data.get('author', ''),
                book_data.get('status', 'to-read'),
                book_data.get('currentChapter', 0),
                book_data.get('totalChapters', 0),
                book_data.get('rating', 0),
                book_data.get('category', ''),
                book_data.get('notes', ''),
                current_time,
                book_id
            ))
            
            # Update cover filename if new cover uploaded
            if cover_filename:
                cursor.execute('''
                    UPDATE books SET cover_filename = ? WHERE id = ?
                ''', (cover_filename, book_id))
            
            conn.commit()
            conn.close()
            
            response = {
                'success': True,
                'id': book_id,
                'coverUrl': f'/covers/{cover_filename}' if cover_filename else None
            }
            self.send_json_response(200, response)
            
        except json.JSONDecodeError:
            self.send_error(400, "Invalid JSON data")
        except sqlite3.OperationalError as e:
            if "no such table" in str(e):
                init_database()
                self.send_error(500, "Database was re-initialized. Please try again.")
            else:
                raise
    
    def handle_delete_book(self, book_id):
        """Delete book"""
        conn = sqlite3.connect(DB_FILE)
        cursor = conn.cursor()
        
        try:
            # Get cover filename to delete
            cursor.execute('SELECT cover_filename FROM books WHERE id = ?', (book_id,))
            row = cursor.fetchone()
            
            if row and row[0]:
                # Delete cover file
                cover_path = os.path.join(COVERS_DIR, row[0])
                if os.path.exists(cover_path):
                    os.remove(cover_path)
            
            # Delete from database
            cursor.execute('DELETE FROM books WHERE id = ?', (book_id,))
            conn.commit()
            
            if cursor.rowcount > 0:
                self.send_json_response(200, {'success': True})
            else:
                self.send_error(404, "Book not found")
        except sqlite3.OperationalError as e:
            if "no such table" in str(e):
                init_database()
                self.send_error(500, "Database was re-initialized.")
            else:
                raise
        finally:
            conn.close()
    
    def handle_upload_cover(self, post_data):
        """Upload cover image separately"""
        try:
            data = json.loads(post_data.decode('utf-8'))
            book_id = data.get('bookId')
            cover_data = data.get('coverData')
            
            if not book_id or not cover_data:
                self.send_error(400, "Missing bookId or coverData")
                return
            
            # Extract base64 data
            if ',' in cover_data:
                cover_data = cover_data.split(',')[1]
            
            # Save file
            cover_filename = f"{book_id}.jpg"
            cover_path = os.path.join(COVERS_DIR, cover_filename)
            
            with open(cover_path, 'wb') as f:
                f.write(base64.b64decode(cover_data))
            
            # Update database
            conn = sqlite3.connect(DB_FILE)
            cursor = conn.cursor()
            cursor.execute('UPDATE books SET cover_filename = ? WHERE id = ?', 
                         (cover_filename, book_id))
            conn.commit()
            conn.close()
            
            response = {
                'success': True,
                'coverUrl': f'/covers/{cover_filename}'
            }
            self.send_json_response(200, response)
            
        except Exception as e:
            self.send_error(500, f"Upload failed: {str(e)}")
    
    def handle_static_file(self, path):
        """Serve static files"""
        if path == '/':
            path = '/index.html'
        
        # Clean path
        path = path.lstrip('/')
        if not path:
            path = 'index.html'
        
        # Security: prevent directory traversal
        if '..' in path:
            self.send_error(403, "Forbidden")
            return
        
        # Check if file exists
        if not os.path.exists(path):
            self.send_error(404, "File not found")
            return
        
        # Determine content type
        mime_type, _ = mimetypes.guess_type(path)
        if not mime_type:
            mime_type = 'text/plain'
        
        # Read and serve file
        with open(path, 'rb') as f:
            content = f.read()
        
        self.send_response(200)
        self.send_header('Content-Type', mime_type)
        self.send_header('Content-Length', str(len(content)))
        self.end_headers()
        self.wfile.write(content)
    
    # Helper methods
    def send_json_response(self, status_code, data):
        """Send JSON response"""
        response = json.dumps(data).encode('utf-8')
        self.send_response(status_code)
        self.send_header('Content-Type', 'application/json')
        self.send_header('Content-Length', str(len(response)))
        self.send_header('Access-Control-Allow-Origin', '*')
        self.end_headers()
        self.wfile.write(response)
    
    def log_message(self, format, *args):
        """Override to reduce log noise"""
        pass

# Main function
def main():
    # Initialize database
    init_database()
    
    # Start server
    server_address = ('', PORT)
    httpd = HTTPServer(server_address, BookTrackerHandler)
    
    print(f"Book Tracker Server running on http://localhost:{PORT}")
    print(f"Database file: {DB_FILE}")
    print(f"Covers directory: {COVERS_DIR}")
    print("Press Ctrl+C to stop the server")
    
    try:
        httpd.serve_forever()
    except KeyboardInterrupt:
        print("\nShutting down server...")
        httpd.server_close()
        print("Server stopped.")

if __name__ == '__main__':
    main()