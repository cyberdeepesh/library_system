from django.shortcuts import render, redirect, get_object_or_404
from django.contrib.auth.decorators import login_required
from .models import User
from django.contrib.auth import login
from django.contrib.auth.views import LoginView, LogoutView
from .models import *
from .forms import StudentSignUpForm
from django.db.models import Sum, Q
from django.contrib import messages

def home(request):
    return render(request, 'core/base.html')

# ==========================================
# AUTHENTICATION VIEWS
# ==========================================

def signup_view(request):
    """Handles student registration."""
    # If the user is already logged in, send them to their dashboard
    if request.user.is_authenticated:
        return redirect('role_redirect')

    if request.method == 'POST':
        form = StudentSignUpForm(request.POST)
        if form.is_valid():
            user = form.save()
            # Log the user in immediately after successful signup
            login(request, user)
            return redirect('role_redirect')
    else:
        # Show an empty form for GET requests
        form = StudentSignUpForm()
        
    # We pass the form to the template context
    return render(request, 'core/signup.html', {'form': form})


class CustomLoginView(LoginView):
    """Handles user login."""
    template_name = 'core/login.html'
    # If a logged-in user visits /login/, redirect them to their dashboard
    redirect_authenticated_user = True 


class CustomLogoutView(LogoutView):
    """Handles user logout."""
    # Redirects the user back to the login page after they log out
    next_page = 'login'

@login_required
def role_redirect(request):
    """
    Traffic cop view: Checks the logged-in user's role 
    and redirects them to their specific dashboard.
    """
    if request.user.role == User.RoleChoices.LIBRARY_KEEPER:
        return redirect('keeper_dashboard')
    else:
        # Default to student dashboard
        return redirect('student_dashboard')

@login_required
def student_dashboard(request):
    """The main landing page for Students. Displays active loans and fines."""
    
    # 1. Get the currently logged-in student
    student = request.user
    
    # 2. Fetch all books the student has borrowed but not yet returned
    active_borrows = BorrowRecord.objects.filter(student=student, is_returned=False).order_by('due_date')
    
    # 3. Calculate the total amount of unpaid fines for this student
    # We use Django's aggregate function to sum up the 'amount' field
    total_fines_dict = Fine.objects.filter(borrow_record__student=student, is_paid=False).aggregate(total=Sum('amount'))
    static_fines = total_fines_dict['total'] or Decimal('0.00')
    live_fines = sum(record.get_accruing_fine() for record in active_borrows)
    
    # If there are no fines, the total will be None, so we default to 0.00
    total_unpaid_fines = static_fines + live_fines
    
    # 4. Package this data into a context dictionary to send to the HTML template
    context = {
        'active_borrows': active_borrows,
        'unpaid_fines': total_unpaid_fines,
    }
    
    return render(request, 'core/student_dashboard.html', context)

@login_required
def keeper_dashboard(request):
    """The main landing page for Library Keepers."""
    # Security check: Kick out students trying to access this page
    if request.user.role != User.RoleChoices.LIBRARY_KEEPER:
        messages.error(request, "Access Denied. You are not a Library Keeper.")
        return redirect('role_redirect')
        
    # Fetch all active loans (books currently checked out by students)
    active_borrows = BorrowRecord.objects.filter(is_returned=False).order_by('due_date')
    
    context = {
        'active_borrows': active_borrows,
    }
    return render(request, 'core/keeper_dashboard.html', context)

@login_required
def book_catalog(request):
    """Displays the library catalog and handles search queries."""
    # Get the search term from the URL (e.g., ?q=harry+potter)
    query = request.GET.get('q', '')
    
    if query:
        # Search for the query in Title, Author First/Last Name, or Category
        books = Book.objects.filter(
            Q(title__icontains=query) |
            Q(authors__first_name__icontains=query) |
            Q(authors__last_name__icontains=query) |
            Q(category__name__icontains=query)
        ).distinct() # .distinct() prevents duplicates if multiple authors match
    else:
        # If no search query, show all books
        books = Book.objects.all()
        
    context = {
        'books': books,
        'query': query,
    }
    return render(request, 'core/book_catalog.html', context)

# core/views.py
from django.shortcuts import render, redirect, get_object_or_404  # <-- Added get_object_or_404
# ... keep your existing imports ...

@login_required
def book_detail(request, book_id):
    """Displays the full details of a single book and its physical copies."""
    # Fetch the book by its ID, or return a 404 Not Found page if it doesn't exist
    book = get_object_or_404(Book, id=book_id)
    
    # Fetch all physical copies associated with this book
    # We use 'copies' because we set related_name='copies' in models.py
    copies = book.copies.all() 
    
    context = {
        'book': book,
        'copies': copies,
    }
    return render(request, 'core/book_detail.html', context)

@login_required
def reserve_book(request, book_id):
    """Handles the logic of a student reserving a book."""
    
    # We only accept POST requests to create database records for security
    if request.method == 'POST':
        book = get_object_or_404(Book, id=book_id)
        
        # 1. Check if the user already has a pending reservation for this exact book
        existing_reservation = Reservation.objects.filter(
            student=request.user, 
            book=book, 
            status=Reservation.StatusChoices.PENDING
        ).exists()
        
        if existing_reservation:
            # Tell the user they are already in line
            messages.warning(request, "You already have a pending reservation for this book.")
        else:
            # 2. Create the reservation
            Reservation.objects.create(
                student=request.user,
                book=book,
                status=Reservation.StatusChoices.PENDING
            )
            # Send a success notification
            messages.success(request, f"Success! You have reserved '{book.title}'. We will notify you when a copy is available.")
            
    # Redirect the user back to the book detail page
    return redirect('book_detail', book_id=book_id)

@login_required
def process_return(request, record_id):
    """Handles the complex logic of returning a book and calculating fines."""
    if request.user.role != User.RoleChoices.LIBRARY_KEEPER:
        return redirect('role_redirect')
        
    if request.method == 'POST':
        record = get_object_or_404(BorrowRecord, id=record_id)
        
        if record.is_returned:
            messages.warning(request, "This book has already been returned.")
            return redirect('keeper_dashboard')
            
        # We use a transaction so if anything crashes, the database rolls back safely
        with transaction.atomic():
            # 1. Update the Borrow Record
            record.is_returned = True
            record.return_date = timezone.now()
            record.save()
            
            # 2. Free up the physical book copy
            book_copy = record.book_copy
            book_copy.status = 'AVAILABLE'
            book_copy.save()
            
            # 3. Check for overdue fines ($1.00 per day late)
            if record.return_date > record.due_date:
                overdue_days = (record.return_date - record.due_date).days
                fine_amount = overdue_days * 1.00 
                
                if fine_amount > 0:
                    Fine.objects.create(
                        borrow_record=record,
                        amount=fine_amount
                    )
                    messages.warning(request, f"Book returned late. A fine of ${fine_amount:.2f} was added to {record.student.username}'s account.")
                    return redirect('keeper_dashboard')
                    
            messages.success(request, f"Successfully returned '{book_copy.book.title}'. Copy {book_copy.copy_number} is now available.")
            
    return redirect('keeper_dashboard')

