#!/data/data/com.termux/files/usr/bin/python3
"""
Book Tracker Server for Termux - FastAPI Version
Modern, async, with OpenAPI documentation
"""

import os
import json
import sqlite3
import base64
import mimetypes
import time
from datetime import datetime
from typing import Optional, List, Dict, Any
from fastapi import FastAPI, HTTPException, UploadFile, File, Form, BackgroundTasks
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse, FileResponse, HTMLResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field, validator
import uvicorn
import traceback

# Configuration
PORT = 8000
DB_FILE = 'books.db'
COVERS_DIR = 'covers'
FRONTEND_DIR = '.'

# Ensure directories exist
os.makedirs(COVERS_DIR, exist_ok=True)

# Initialize FastAPI app
app = FastAPI(
    title="Book Tracker API",
    description="A modern book tracking application with FastAPI backend",
    version="1.0.0",
    docs_url="/api/docs",
    redoc_url="/api/redoc"
)

# Add CORS middleware
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# Pydantic Models
class BookBase(BaseModel):
    title: str = Field(..., min_length=1, max_length=200)
    author: str = Field(..., min_length=1, max_length=100)
    status: str = Field("to-read", regex="^(reading|completed|to-read|on-hold|dropped)$")
    current_chapter: int = Field(0, ge=0)
    total_chapters: int = Field(0, ge=0)
    rating: int = Field(0, ge=0, le=5)
    category: str = Field("", max_length=50)
    notes: str = Field("", max_length=1000)
    
    @validator('current_chapter')
    def validate_current_chapter(cls, v, values):
        if 'total_chapters' in values and values['total_chapters'] > 0:
            if v > values['total_chapters']:
                raise ValueError('Current chapter cannot exceed total chapters')
        return v

class BookCreate(BookBase):
    cover_data: Optional[str] = None

class BookUpdate(BookBase):
    title: Optional[str] = None
    author: Optional[str] = None
    cover_data: Optional[str] = None

class BookResponse(BookBase):
    id: str
    cover_filename: Optional[str]
    cover_url: Optional[str]
    created_at: int
    updated_at: int
    
    class Config:
        orm_mode = True

class StatsResponse(BaseModel):
    total_books: int
    by_status: Dict[str, int]
    total_pages: int
    avg_progress: float
    by_category: Dict[str, int]

# Database Functions
def get_db_connection():
    """Get SQLite database connection"""
    conn = sqlite3.connect(DB_FILE)
    conn.row_factory = sqlite3.Row
    return conn

def init_database():
    """Initialize the database with proper schema"""
    conn = get_db_connection()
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
    cursor.execute('CREATE INDEX IF NOT EXISTS idx_rating ON books(rating)')
    cursor.execute('CREATE INDEX IF NOT EXISTS idx_created ON books(created_at)')
    
    conn.commit()
    conn.close()
    print(f"✅ Database initialized at {DB_FILE}")

def save_cover_image(book_id: str, cover_data: str) -> str:
    """Save cover image and return filename"""
    if not cover_data:
        return ""
    
    # Extract base64 data
    if ',' in cover_data:
        cover_data = cover_data.split(',')[1]
    
    # Generate filename
    cover_filename = f"{book_id}.jpg"
    cover_path = os.path.join(COVERS_DIR, cover_filename)
    
    try:
        with open(cover_path, 'wb') as f:
            f.write(base64.b64decode(cover_data))
        return cover_filename
    except Exception as e:
        print(f"Error saving cover: {e}")
        return ""

# Event Handlers
@app.on_event("startup")
async def startup_event():
    """Initialize database on startup"""
    init_database()
    print(f"🚀 Book Tracker API starting on port {PORT}")

# Static Files
app.mount("/covers", StaticFiles(directory=COVERS_DIR), name="covers")
app.mount("/static", StaticFiles(directory=FRONTEND_DIR), name="static")
app.mount("/logo", StaticFiles(directory="logo"), name="logo")

# API Routes
@app.get("/", response_class=HTMLResponse)
async def read_root():
    """Serve the main HTML page"""
    with open('index.html', 'r') as f:
        return HTMLResponse(content=f.read())

@app.get("/api/health")
async def health_check():
    """Health check endpoint"""
    return {"status": "healthy", "timestamp": int(time.time())}

@app.get("/api/books", response_model=List[BookResponse])
async def get_books(
    status: Optional[str] = None,
    author: Optional[str] = None,
    min_rating: Optional[int] = None,
    sort_by: str = "updated_at",
    sort_order: str = "desc"
):
    """Get all books with optional filtering and sorting"""
    conn = get_db_connection()
    cursor = conn.cursor()
    
    # Build query
    query = "SELECT * FROM books WHERE 1=1"
    params = []
    
    if status:
        query += " AND status = ?"
        params.append(status)
    
    if author:
        query += " AND author LIKE ?"
        params.append(f"%{author}%")
    
    if min_rating is not None:
        query += " AND rating >= ?"
        params.append(min_rating)
    
    # Add sorting
    valid_sort_fields = ["title", "author", "status", "rating", "created_at", "updated_at"]
    sort_by = sort_by if sort_by in valid_sort_fields else "updated_at"
    sort_order = "DESC" if sort_order.lower() == "desc" else "ASC"
    query += f" ORDER BY {sort_by} {sort_order}"
    
    try:
        cursor.execute(query, params)
        books = []
        for row in cursor.fetchall():
            book = dict(row)
            if book['cover_filename']:
                book['cover_url'] = f"/covers/{book['cover_filename']}"
            else:
                book['cover_url'] = None
            books.append(book)
        
        return books
    finally:
        conn.close()

@app.get("/api/book/{book_id}", response_model=BookResponse)
async def get_book(book_id: str):
    """Get a single book by ID"""
    conn = get_db_connection()
    cursor = conn.cursor()
    
    try:
        cursor.execute('SELECT * FROM books WHERE id = ?', (book_id,))
        row = cursor.fetchone()
        
        if not row:
            raise HTTPException(status_code=404, detail="Book not found")
        
        book = dict(row)
        if book['cover_filename']:
            book['cover_url'] = f"/covers/{book['cover_filename']}"
        else:
            book['cover_url'] = None
        
        return book
    finally:
        conn.close()

@app.post("/api/books", response_model=Dict[str, Any])
async def create_book(book: BookCreate):
    """Create a new book"""
    # Generate unique ID
    book_id = str(int(time.time() * 1000))
    
    # Handle cover image
    cover_filename = ""
    if book.cover_data:
        cover_filename = save_cover_image(book_id, book.cover_data)
    
    # Save to database
    conn = get_db_connection()
    cursor = conn.cursor()
    
    current_time = int(time.time())
    
    try:
        cursor.execute('''
            INSERT INTO books 
            (id, title, author, status, current_chapter, total_chapters, 
             rating, category, notes, cover_filename, created_at, updated_at)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        ''', (
            book_id,
            book.title,
            book.author,
            book.status,
            book.current_chapter,
            book.total_chapters,
            book.rating,
            book.category,
            book.notes,
            cover_filename,
            current_time,
            current_time
        ))
        
        conn.commit()
        
        return {
            "success": True,
            "id": book_id,
            "cover_url": f"/covers/{cover_filename}" if cover_filename else None
        }
    except sqlite3.Error as e:
        conn.rollback()
        raise HTTPException(status_code=500, detail=f"Database error: {str(e)}")
    finally:
        conn.close()

@app.put("/api/book/{book_id}", response_model=Dict[str, Any])
async def update_book(book_id: str, book: BookUpdate):
    """Update an existing book"""
    conn = get_db_connection()
    cursor = conn.cursor()
    
    # Check if book exists
    cursor.execute('SELECT * FROM books WHERE id = ?', (book_id,))
    existing = cursor.fetchone()
    
    if not existing:
        raise HTTPException(status_code=404, detail="Book not found")
    
    # Handle cover update
    cover_filename = existing['cover_filename']
    if book.cover_data:
        # Remove old cover if exists
        if cover_filename:
            old_cover = os.path.join(COVERS_DIR, cover_filename)
            if os.path.exists(old_cover):
                os.remove(old_cover)
        
        # Save new cover
        cover_filename = save_cover_image(book_id, book.cover_data)
    
    # Update database
    current_time = int(time.time())
    
    # Use existing values if not provided in update
    update_data = {
        'title': book.title or existing['title'],
        'author': book.author or existing['author'],
        'status': book.status or existing['status'],
        'current_chapter': book.current_chapter or existing['current_chapter'],
        'total_chapters': book.total_chapters or existing['total_chapters'],
        'rating': book.rating or existing['rating'],
        'category': book.category or existing['category'],
        'notes': book.notes or existing['notes'],
        'cover_filename': cover_filename,
        'updated_at': current_time
    }
    
    try:
        cursor.execute('''
            UPDATE books SET
            title = ?, author = ?, status = ?, current_chapter = ?,
            total_chapters = ?, rating = ?, category = ?, notes = ?,
            cover_filename = ?, updated_at = ?
            WHERE id = ?
        ''', (
            update_data['title'],
            update_data['author'],
            update_data['status'],
            update_data['current_chapter'],
            update_data['total_chapters'],
            update_data['rating'],
            update_data['category'],
            update_data['notes'],
            update_data['cover_filename'],
            update_data['updated_at'],
            book_id
        ))
        
        conn.commit()
        
        return {
            "success": True,
            "id": book_id,
            "cover_url": f"/covers/{cover_filename}" if cover_filename else None
        }
    except sqlite3.Error as e:
        conn.rollback()
        raise HTTPException(status_code=500, detail=f"Database error: {str(e)}")
    finally:
        conn.close()

@app.delete("/api/book/{book_id}")
async def delete_book(book_id: str):
    """Delete a book"""
    conn = get_db_connection()
    cursor = conn.cursor()
    
    try:
        # Get cover filename to delete
        cursor.execute('SELECT cover_filename FROM books WHERE id = ?', (book_id,))
        row = cursor.fetchone()
        
        # Delete cover file if exists
        if row and row['cover_filename']:
            cover_path = os.path.join(COVERS_DIR, row['cover_filename'])
            if os.path.exists(cover_path):
                os.remove(cover_path)
        
        # Delete from database
        cursor.execute('DELETE FROM books WHERE id = ?', (book_id,))
        conn.commit()
        
        if cursor.rowcount == 0:
            raise HTTPException(status_code=404, detail="Book not found")
        
        return {"success": True, "message": "Book deleted successfully"}
    except sqlite3.Error as e:
        conn.rollback()
        raise HTTPException(status_code=500, detail=f"Database error: {str(e)}")
    finally:
        conn.close()

@app.get("/api/stats", response_model=StatsResponse)
async def get_stats():
    """Get reading statistics"""
    conn = get_db_connection()
    cursor = conn.cursor()
    
    try:
        # Total books
        cursor.execute('SELECT COUNT(*) FROM books')
        total_books = cursor.fetchone()[0]
        
        # Books by status
        cursor.execute('SELECT status, COUNT(*) FROM books GROUP BY status')
        status_counts = {row[0]: row[1] for row in cursor.fetchall()}
        
        # Books by category
        cursor.execute('SELECT category, COUNT(*) FROM books WHERE category != "" GROUP BY category')
        category_counts = {row[0]: row[1] for row in cursor.fetchall()}
        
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
        
        return StatsResponse(
            total_books=total_books,
            by_status=status_counts,
            by_category=category_counts,
            total_pages=total_pages,
            avg_progress=round(avg_progress, 1)
        )
    finally:
        conn.close()

@app.post("/api/upload-cover")
async def upload_cover(
    book_id: str = Form(...),
    cover_file: UploadFile = File(...)
):
    """Upload cover image separately"""
    # Validate file type
    if not cover_file.content_type.startswith('image/'):
        raise HTTPException(status_code=400, detail="File must be an image")
    
    # Generate filename
    cover_filename = f"{book_id}.jpg"
    cover_path = os.path.join(COVERS_DIR, cover_filename)
    
    # Save file
    try:
        contents = await cover_file.read()
        with open(cover_path, 'wb') as f:
            f.write(contents)
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Failed to save image: {str(e)}")
    
    # Update database
    conn = get_db_connection()
    cursor = conn.cursor()
    
    try:
        cursor.execute('UPDATE books SET cover_filename = ? WHERE id = ?', 
                      (cover_filename, book_id))
        conn.commit()
        
        return {
            "success": True,
            "cover_url": f"/covers/{cover_filename}"
        }
    except sqlite3.Error as e:
        raise HTTPException(status_code=500, detail=f"Database error: {str(e)}")
    finally:
        conn.close()

# Error handlers
@app.exception_handler(HTTPException)
async def http_exception_handler(request, exc):
    return JSONResponse(
        status_code=exc.status_code,
        content={"error": exc.detail}
    )

@app.exception_handler(Exception)
async def general_exception_handler(request, exc):
    print(f"Unhandled error: {exc}")
    traceback.print_exc()
    return JSONResponse(
        status_code=500,
        content={"error": "Internal server error"}
    )

if __name__ == "__main__":
    # Start the FastAPI server
    print(f"📚 Book Tracker - FastAPI Edition")
    print(f"🌐 API Documentation: http://localhost:{PORT}/api/docs")
    print(f"📖 ReDoc Documentation: http://localhost:{PORT}/api/redoc")
    print(f"📁 Covers directory: {COVERS_DIR}")
    print(f"💾 Database: {DB_FILE}")
    print("\n🎯 Endpoints:")
    print(f"  GET  /api/books         - List all books")
    print(f"  POST /api/books         - Add new book")
    print(f"  GET  /api/book/{{id}}     - Get book details")
    print(f"  PUT  /api/book/{{id}}     - Update book")
    print(f"  DELETE /api/book/{{id}}   - Delete book")
    print(f"  GET  /api/stats         - Get statistics")
    print(f"  GET  /api/health        - Health check")
    
    uvicorn.run(
        app,
        host="0.0.0.0",
        port=PORT,
        log_level="info"
    )