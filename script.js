// Configuration
const API_BASE_URL = window.location.origin; // Same origin since we're serving from FastAPI

// Toast notification
function showToast(message, type = 'success') {
    const toast = document.getElementById('toast');
    toast.textContent = message;
    toast.className = `toast show ${type}`;
    
    setTimeout(() => {
        toast.className = toast.className.replace(' show', '');
    }, 3000);
}

// API Functions
async function fetchBooks() {
    try {
        const response = await fetch(`${API_BASE_URL}/api/books`);
        if (!response.ok) throw new Error('Failed to fetch books');
        return await response.json();
    } catch (error) {
        console.error('Error fetching books:', error);
        showToast('Failed to load books', 'error');
        return [];
    }
}

async function fetchBook(bookId) {
    try {
        const response = await fetch(`${API_BASE_URL}/api/book/${bookId}`);
        if (!response.ok) throw new Error('Book not found');
        return await response.json();
    } catch (error) {
        console.error('Error fetching book:', error);
        showToast('Book not found', 'error');
        return null;
    }
}

async function createBook(bookData) {
    try {
        const response = await fetch(`${API_BASE_URL}/api/books`, {
            method: 'POST',
            headers: {
                'Content-Type': 'application/json',
            },
            body: JSON.stringify(bookData)
        });
        
        const result = await response.json();
        
        if (!response.ok) {
            throw new Error(result.error || 'Failed to create book');
        }
        
        showToast('Book added successfully!');
        return result;
    } catch (error) {
        console.error('Error creating book:', error);
        showToast(error.message, 'error');
        throw error;
    }
}

async function updateBook(bookId, bookData) {
    try {
        const response = await fetch(`${API_BASE_URL}/api/book/${bookId}`, {
            method: 'PUT',
            headers: {
                'Content-Type': 'application/json',
            },
            body: JSON.stringify(bookData)
        });
        
        const result = await response.json();
        
        if (!response.ok) {
            throw new Error(result.error || 'Failed to update book');
        }
        
        showToast('Book updated successfully!');
        return result;
    } catch (error) {
        console.error('Error updating book:', error);
        showToast(error.message, 'error');
        throw error;
    }
}

async function deleteBook(bookId) {
    if (!confirm('Are you sure you want to delete this book?')) {
        return false;
    }
    
    try {
        const response = await fetch(`${API_BASE_URL}/api/book/${bookId}`, {
            method: 'DELETE'
        });
        
        const result = await response.json();
        
        if (!response.ok) {
            throw new Error(result.error || 'Failed to delete book');
        }
        
        showToast('Book deleted successfully!');
        return true;
    } catch (error) {
        console.error('Error deleting book:', error);
        showToast(error.message, 'error');
        return false;
    }
}

async function fetchStats() {
    try {
        const response = await fetch(`${API_BASE_URL}/api/stats`);
        if (!response.ok) throw new Error('Failed to fetch stats');
        return await response.json();
    } catch (error) {
        console.error('Error fetching stats:', error);
        return null;
    }
}

async function uploadCover(bookId, coverData) {
    try {
        const formData = new FormData();
        formData.append('book_id', bookId);
        
        // Convert base64 to blob if it's base64
        if (coverData.startsWith('data:')) {
            const blob = dataURLtoBlob(coverData);
            formData.append('cover_file', blob, `${bookId}.jpg`);
        }
        
        const response = await fetch(`${API_BASE_URL}/api/upload-cover`, {
            method: 'POST',
            body: formData
        });
        
        const result = await response.json();
        
        if (!response.ok) {
            throw new Error(result.error || 'Failed to upload cover');
        }
        
        return result.cover_url;
    } catch (error) {
        console.error('Error uploading cover:', error);
        return null;
    }
}

// Helper function to convert base64 to blob
function dataURLtoBlob(dataurl) {
    const arr = dataurl.split(',');
    const mime = arr[0].match(/:(.*?);/)[1];
    const bstr = atob(arr[1]);
    let n = bstr.length;
    const u8arr = new Uint8Array(n);
    
    while (n--) {
        u8arr[n] = bstr.charCodeAt(n);
    }
    
    return new Blob([u8arr], { type: mime });
}

// Update your existing form submission in script.js
// Replace the old API calls with these new functions

// Example: Update the saveBook function
async function saveBook(bookData, isEditing = false, bookId = null) {
    try {
        let result;
        
        if (isEditing && bookId) {
            result = await updateBook(bookId, bookData);
        } else {
            result = await createBook(bookData);
        }
        
        // Refresh book list
        await loadBooks();
        closeBookModal();
        
        return result;
    } catch (error) {
        console.error('Error saving book:', error);
        return null;
    }
}