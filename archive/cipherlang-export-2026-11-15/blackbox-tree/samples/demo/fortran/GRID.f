C-------------------------------------------------------------------
C Legacy structural-grid solver (thermal analysis, 1994)
C-------------------------------------------------------------------
      PROGRAM GRID
      DIMENSION T(100)
      DO 10 I = 1, 100
         T(I) = 20.0
 10   CONTINUE
      CALL HEATSTEP(T, 100)
      CALL HEATSTEP(T, 100)
      PRINT *, 'T(50)=', T(50)
      END

      SUBROUTINE HEATSTEP(T, N)
      DIMENSION T(N)
      INTEGER I
      DO 20 I = 2, N-1
         IF (T(I) .GT. 50.0) THEN
            T(I) = T(I) - 0.5
         ELSE
            T(I) = T(I) + 1.0
         ENDIF
 20   CONTINUE
      END
