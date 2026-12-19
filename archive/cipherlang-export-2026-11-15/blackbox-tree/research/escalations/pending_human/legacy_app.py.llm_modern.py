# LEGACY APP — Python 2 era, monolithic, global state, unstructured
# This code was written circa 2008 and has not been maintained.
# It contains print statements, string formatting with %, global vars,
# no functions for core logic, and a 500-line style main.

import sys

total_sales = 0
customers = []
tax_rate = 0.15
discount_threshold = 1000

def log(msg):
    print("LOG:", msg)

# monolithic business logic straightline
# (in real legacy this would be 200+ lines)

def process_order(name, amount, items):
    global total_sales
    log("processing order for " + name)
    if amount > discount_threshold:
        discount = amount * 0.10
        print("Applying 10% discount")
    else:
        discount = 0
    tax = (amount - discount) * tax_rate
    final = amount - discount + tax
    total_sales = total_sales + final
    customers.append(name)
    print("Order total: " + str(final))
    return final

# unstructured data handling
data = []
for i in range(5):
    data.append(i)
print("Data:", data)

# global state report
print("Total sales: %f" % total_sales)
print("Customers: %s" % customers)

# Python 2 idioms
print(>> sys.stderr, "stderr legacy")
x = 1
if x == 1:
    print("x is 1")
    print("done")

# outdated syntax patterns Blackbox should detect:
# - print statement without parentheses
# - print >> redirection
# - string % formatting
# - global mutation
# - no modular boundaries
