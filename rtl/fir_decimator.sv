`timescale 1ns / 1ps
//////////////////////////////////////////////////////////////////////////////////
// Company: 
// Engineer: 
// 
// Create Date: 11/21/2026 09:20:17 PM
// Design Name: 
// Module Name: fir_decimator
// Project Name: 
// Target Devices: 
// Tool Versions: 
// Description: 
// 
// Dependencies: 
// 
// Revision:
// Revision 0.01 - File Created
// Additional Comments:
// 
//////////////////////////////////////////////////////////////////////////////////


module fir_decimator(
    input logic clk,
    input logic rst,
    input logic fir_start,
    
    input logic signed [16:0] i_reg [0:19],
    input logic signed [16:0] q_reg [0:19],
    
    output logic out_valid,
    output logic signed [31:0] i_out,
    output logic signed [31:0] q_out
    
    );
    localparam logic signed [15:0] h [0:19] = '{
        -16'sd27,
        -16'sd104,
        -16'sd245,
        -16'sd373,
        -16'sd250,
        16'sd413,
        16'sd1742,
        16'sd3542,
        16'sd5298,
        16'sd6387,
        16'sd6387,
        16'sd5298,
        16'sd3542,
        16'sd1742,
        16'sd413,
        -16'sd250,
        -16'sd373,
        -16'sd245,
        -16'sd104,
        -16'sd27
    };
    logic signed [32:0] i_product;
    logic signed [32:0] q_product;
    
    logic signed [37:0] i_acc;
    logic signed [37:0] q_acc;
    
    logic [4:0] tap_index;
    logic busy;
    // this needs to be written carefully as to prevent 40 multipliers from being generated
    // they'll only be 2, whos input will be controlled by a multiplexer
    assign i_product = i_reg[tap_index] * h[tap_index];
    assign q_product = q_reg[tap_index] * h[tap_index];
    
    // now we need the multiplexer and mult control logic
    always_ff @(posedge clk) begin
        if(rst) begin
            i_acc <= 38'b0;
            q_acc <= 38'b0;
            tap_index <= 5'b0;
            busy <= 1'b0;
            
            i_out <= 32'b0;
            q_out <= 32'b0;
            out_valid <= 1'b0;
        end
        else begin
            // make sure out_valid is low until multiplying is done
            // it will take ~20 cycles 
            out_valid <= 1'b0;
            // at the start set all to 0
            if (fir_start && !busy) begin
                busy <= 1'b1;
                tap_index <= 5'b0;
                i_acc <= 38'b0;
                q_acc <= 38'b0;
            end // begin accumulating
            else if(busy) begin
                i_acc <= i_acc + i_product;
                q_acc <= q_acc + q_product; 
                if(tap_index == 5'd19) begin
                    // done accumulating it can now write to output
                    // must do the final add here since at this point
                    // only 19 have been accumulated this is to get the last
                    i_out <= i_acc + i_product;
                    q_out <= q_acc + q_product;
                    
                    out_valid <= 1'b1;
                    // idle now
                    busy <= 1'b0;
                end
                else begin
                    // when we havent finished inc by 1
                    tap_index <= tap_index + 5'd1;
                end
            end
        end
    end
    
    
endmodule
