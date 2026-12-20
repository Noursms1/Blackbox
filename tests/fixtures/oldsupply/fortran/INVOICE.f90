program old_suppy_invoice
  implicit none
  real(8) :: quantity, unit_price, revenue, cogs, profit, margin
  quantity = 30.0d0
  unit_price = 12.0d0
  cogs = 217.50d0
  revenue = quantity * unit_price
  profit = revenue - cogs
  ! No zero-revenue guard in this legacy calculation sample.
  margin = (profit / revenue) * 100.0d0
  print *, "Revenue:", revenue
  print *, "Gross profit:", profit
  print *, "Gross margin %:", margin
end program old_suppy_invoice
