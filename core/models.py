# core/models.py
from django.db import models
from django.contrib.auth.models import AbstractUser
from django.forms import ValidationError
from django.utils import timezone
from datetime import timedelta
from django.core.validators import MinValueValidator, MaxValueValidator
from django.db import transaction
from decimal import Decimal

# ==========================================
# 1. USER SYSTEM
# ==========================================
class User(AbstractUser):
    class RoleChoices(models.TextChoices):
        STUDENT = 'STUDENT', 'Student'
        LIBRARY_KEEPER = 'KEEPER', 'Library Keeper'

    role = models.CharField(max_length=10, choices=RoleChoices.choices, default=RoleChoices.STUDENT)
    phone_number = models.CharField(max_length=15, blank=True, null=True)
    max_books_allowed = models.PositiveIntegerField(default=3, help_text="Maximum books a student can hold at once.")

    def __str__(self):
        return f"{self.username} ({self.get_role_display()})"

# ==========================================
# 2. CATALOG & SEARCH ENTITIES
# ==========================================
class Category(models.Model):
    name = models.CharField(max_length=100, unique=True)
    description = models.TextField(blank=True)

    class Meta:
        verbose_name_plural = "Categories"

    def __str__(self):
        return self.name

class Author(models.Model):
    first_name = models.CharField(max_length=100)
    last_name = models.CharField(max_length=100)
    biography = models.TextField(blank=True)

    def __str__(self):
        return f"{self.last_name}, {self.first_name}"

class Book(models.Model):
    """Holds the metadata for a book. NOT the physical copy."""
    title = models.CharField(max_length=255)
    authors = models.ManyToManyField(Author, related_name='books')
    category = models.ForeignKey(Category, on_delete=models.SET_NULL, null=True, related_name='books')
    isbn = models.CharField(max_length=13, unique=True)
    publisher = models.CharField(max_length=255, blank=True)
    publication_year = models.PositiveIntegerField(blank=True, null=True)
    description = models.TextField(blank=True)
    # This assumes you have Pillow installed for images: pip install Pillow
    cover_image = models.ImageField(upload_to='book_covers/', blank=True, null=True)

    def __str__(self):
        return self.title

# ==========================================
# 3. PHYSICAL INVENTORY
# ==========================================
class BookCopy(models.Model):
    """Represents a specific physical book on a shelf."""
    class StatusChoices(models.TextChoices):
        AVAILABLE = 'AVAILABLE', 'Available'
        ON_LOAN = 'ON_LOAN', 'On Loan'
        LOST = 'LOST', 'Lost'
        MAINTENANCE = 'MAINTENANCE', 'Maintenance'

    book = models.ForeignKey(Book, on_delete=models.CASCADE, related_name='copies')
    copy_number = models.CharField(max_length=50, unique=True, help_text="Barcode or unique library ID")
    status = models.CharField(max_length=15, choices=StatusChoices.choices, default=StatusChoices.AVAILABLE)
    location_rack = models.CharField(max_length=50, blank=True, help_text="e.g., Rack A3, Shelf 2")

    class Meta:
        verbose_name_plural = "Book Copies"

    def __str__(self):
        return f"{self.book.title} (Copy: {self.copy_number})"

# ==========================================
# 4. CIRCULATION (LOANS & FINES)
# ==========================================
def get_due_date():
    return timezone.now() + timedelta(days=14)

class BorrowRecord(models.Model):
    student = models.ForeignKey(User, on_delete=models.CASCADE, limit_choices_to={'role': 'STUDENT'}, related_name='borrowed_records')
    book_copy = models.ForeignKey(BookCopy, on_delete=models.CASCADE, related_name='borrow_records')
    issue_date = models.DateTimeField(default=timezone.now)
    due_date = models.DateTimeField(default=get_due_date)
    return_date = models.DateTimeField(null=True, blank=True)
    is_returned = models.BooleanField(default=False)
    
    def get_accruing_fine(self):
        """
        ALGORITHM: Calculates the live fine for a book.
        Rate: $1.00 per day overdue.
        """
        # If already returned, the final fine is stored in the Fine table.
        if self.is_returned:
            if hasattr(self, 'fine'):
                return self.fine.amount
            return Decimal('0.00')
            
        # If not returned, compare today's date with the due date
        now = timezone.now()
        if now > self.due_date:
            overdue_days = (now - self.due_date).days
            daily_rate = Decimal('1.00')
            return overdue_days * daily_rate
            
        # If not overdue, fine is $0.00
        return Decimal('0.00')

    def __str__(self):
        return f"{self.student.username} -> {self.book_copy.copy_number}"

class Fine(models.Model):
    borrow_record = models.OneToOneField(BorrowRecord, on_delete=models.CASCADE, related_name='fine')
    amount = models.DecimalField(max_digits=6, decimal_places=2, default=0.00)
    is_paid = models.BooleanField(default=False)
    paid_on = models.DateTimeField(null=True, blank=True)

    def __str__(self):
        return f"Fine: ${self.amount} for {self.borrow_record}"

# ==========================================
# 5. RESERVATIONS & REVIEWS
# ==========================================
class Reservation(models.Model):
    """Allows a student to reserve a book that is currently checked out."""
    class StatusChoices(models.TextChoices):
        PENDING = 'PENDING', 'Pending'
        FULFILLED = 'FULFILLED', 'Fulfilled'
        CANCELLED = 'CANCELLED', 'Cancelled'

    student = models.ForeignKey(User, on_delete=models.CASCADE, limit_choices_to={'role': 'STUDENT'}, related_name='reservations')
    book = models.ForeignKey(Book, on_delete=models.CASCADE, related_name='reservations')
    reservation_date = models.DateTimeField(default=timezone.now, null=True)
    status = models.CharField(max_length=15, choices=StatusChoices.choices, default=StatusChoices.PENDING)

    def __str__(self):
        return f"{self.student.username} reserved {self.book.title}"

    def save(self, *args, **kwargs):
        # Check if this reservation already exists in the database
        if self.pk:
            # Get the old version of this reservation from the database
            old_reservation = Reservation.objects.get(pk=self.pk)
            
            # If the status is CHANGING from something else TO Fulfilled
            if old_reservation.status != self.StatusChoices.FULFILLED and self.status == self.StatusChoices.FULFILLED:
                
                # Use a transaction so if anything fails, it rolls back all changes safely
                with transaction.atomic():
                    # 1. Find a physical copy that is currently available
                    available_copy = self.book.copies.filter(status='AVAILABLE').first()
                    
                    if not available_copy:
                        raise ValidationError(f"Cannot fulfill reservation: No physical copies of '{self.book.title}' are currently available.")
                    
                    # 2. Create the Borrow Record
                    BorrowRecord.objects.create(
                        student=self.student,
                        book_copy=available_copy
                        # issue_date and due_date will use their default values automatically
                    )
                    
                    # 3. Mark the physical copy as 'On Loan' so nobody else can take it
                    available_copy.status = 'ON_LOAN' # Assuming 'ON_LOAN' matches BookCopy.StatusChoices
                    available_copy.save()

        # Call the original save method to actually save the Reservation record
        super().save(*args, **kwargs)

class Review(models.Model):
    """Allows students to rate books out of 5 stars."""
    student = models.ForeignKey(User, on_delete=models.CASCADE, limit_choices_to={'role': 'STUDENT'}, related_name='reviews')
    book = models.ForeignKey(Book, on_delete=models.CASCADE, related_name='reviews')
    rating = models.PositiveIntegerField(validators=[MinValueValidator(1), MaxValueValidator(5)])
    comment = models.TextField(blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    def __str__(self):
        return f"{self.rating} Stars by {self.student.username} for {self.book.title}"